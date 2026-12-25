"""Documentation retirée de la version publique."""
import html
from pathlib import Path

import pytest

from tests.test_sec_codeql_6a import _appels_str_de_l_exception

APP = Path(__file__).resolve().parent.parent
TEMOIN = "détail interne témoin C:/chemin/fictif"

def _lever(exc):
    def _fonction(*args, **kwargs):
        raise exc
    return _fonction

def _annonces(app):
    with app.session_transaction() as session:
        return [texte for _, texte in session.get('_flashes', [])]

def _visible(app, reponse):
    """Documentation retirée de la version publique."""
    return html.unescape(reponse.get_data(as_text=True)) + ' ' + ' '.join(_annonces(app))

FICHE_FOURNISSEUR = {'id_fournisseur': 'FRN-FICTIF', 'nom': 'Fournisseur fictif', 'famille': 'Autre'}
FICHE_CONTRAT = {'id_contrat': 'CTR-FICTIF', 'id_fournisseur': 'FRN-FICTIF', 'objet': 'Objet fictif', 'statut': 'Actif',
                 'id_bien': '', 'id_societe': ''}
FICHE_GESTIONNAIRE = {'id_gestionnaire': 'GES-FICTIF', 'nom': 'Gestionnaire fictif', 'forme_juridique': '',
                      'statut': 'Actif', 'taux_honoraires_pct': 0, 'forfait_honoraires_centimes': 0}
FICHE_SYNDIC = {'id_syndic': 'SYN-FICTIF', 'nom': 'Syndic fictif', 'forme_juridique': '', 'statut': 'Actif',
                'honoraires_syndic_annuel_centimes': 0}

CAS_FICHES = {
    'fournisseur_ajouter': ('/fournisseurs/ajouter', {'nom': 'Fournisseur fictif', 'famille': 'Autre'}, {},
                            'routes.fournisseurs.add_fournisseur'),
    'fournisseur_modifier': ('/fournisseurs/FRN-FICTIF/modifier', {'nom': 'Fournisseur fictif', 'famille': 'Autre'},
                             {'routes.fournisseurs.get_fournisseur': lambda *a: dict(FICHE_FOURNISSEUR)},
                             'routes.fournisseurs.update_fournisseur'),
    'contrat_ajouter': ('/fournisseurs/contrats/ajouter',
                        {'id_fournisseur': 'FRN-FICTIF', 'objet': 'Objet fictif', 'id_societe': 'SOC-FICTIF'}, {},
                        'routes.fournisseurs.add_contrat'),

    'contrat_modifier': ('/fournisseurs/contrats/CTR-FICTIF/modifier',
                         {'id_fournisseur': 'FRN-FICTIF', 'objet': 'Objet fictif', 'id_societe': ''},
                         {'routes.fournisseurs.get_contrat': lambda *a: dict(FICHE_CONTRAT)},
                         'routes.fournisseurs.update_contrat'),
    'gestionnaire_ajouter': ('/gestionnaires/ajouter', {'nom': 'Gestionnaire fictif'}, {},
                             'routes.gestionnaires.insert_gestionnaire'),
    'gestionnaire_modifier': ('/gestionnaires/GES-FICTIF/modifier', {'nom': 'Gestionnaire fictif'},
                              {'routes.gestionnaires.get_gestionnaire': lambda *a: dict(FICHE_GESTIONNAIRE)},
                              'routes.gestionnaires.update_gestionnaire'),
    'syndic_ajouter': ('/syndics/ajouter', {'nom': 'Syndic fictif'}, {}, 'routes.syndics.insert_syndic'),
    'syndic_modifier': ('/syndics/SYN-FICTIF/modifier', {'nom': 'Syndic fictif'},
                        {'routes.syndics.get_syndic': lambda *a: dict(FICHE_SYNDIC)},
                        'routes.syndics.update_syndic'),
}

def _poster_fiche(app_test, monkeypatch, cle, exc):
    url, donnees, existence, cible = CAS_FICHES[cle]
    for chemin, remplacement in existence.items():
        monkeypatch.setattr(chemin, remplacement)
    monkeypatch.setattr(cible, _lever(exc))
    return app_test.post(url, data=donnees)

@pytest.mark.parametrize('cle', sorted(CAS_FICHES))
def test_fiche_un_refus_metier_garde_son_texte_a_l_ecran(app_test, monkeypatch, cle):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = f"Refus fictif {cle} : corrigez la saisie puis recommencez."
    reponse = _poster_fiche(app_test, monkeypatch, cle, RefusMetier(texte))
    assert texte in _visible(app_test, reponse)

@pytest.mark.parametrize('cle', sorted(CAS_FICHES))
def test_fiche_une_erreur_interne_donne_le_message_generique_et_le_detail_au_journal(app_test, monkeypatch, caplog, cle):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    reponse = _poster_fiche(app_test, monkeypatch, cle, ValueError(TEMOIN))
    visible = _visible(app_test, reponse)
    assert MESSAGE_ERREUR_INTERNE in visible
    assert TEMOIN not in visible
    assert TEMOIN in caplog.text

def test_gestionnaire_un_iban_invalide_garde_son_texte_a_l_ecran(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.gestionnaires.insert_gestionnaire', _lever(AssertionError('ne doit pas être appelée')))
    reponse = app_test.post('/gestionnaires/ajouter', data={'nom': 'Gestionnaire fictif', 'iban': 'FR00 0000 0000'})
    visible = _visible(app_test, reponse)
    assert "IBAN « FR00 0000 0000 » invalide (échec du contrôle mod-97)" in visible
    assert "rien n'a été enregistré" in visible

@pytest.mark.parametrize('url,champ,libelle,ecriture', [
    ('/gestionnaires/ajouter', 'forfait_honoraires_centimes', 'Forfait honoraires (€/mois)', 'routes.gestionnaires.insert_gestionnaire'),
    ('/gestionnaires/ajouter', 'taux_honoraires_pct', 'Taux honoraires (%)', 'routes.gestionnaires.insert_gestionnaire'),
    ('/syndics/ajouter', 'honoraires_syndic_annuel_centimes', 'Honoraires forfaitaires syndic (EUR/an)', 'routes.syndics.insert_syndic'),
], ids=['gestionnaire_forfait', 'gestionnaire_taux', 'syndic'])
def test_r1_un_montant_illisible_nomme_son_champ_a_l_ecran(app_test, monkeypatch, url, champ, libelle, ecriture):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import MSG_NOMBRE_ILLISIBLE
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    monkeypatch.setattr(ecriture, _lever(AssertionError('ne doit pas être appelée')))
    reponse = app_test.post(url, data={'nom': 'Contact fictif', champ: 'douze'})
    visible = _visible(app_test, reponse)
    assert MSG_NOMBRE_ILLISIBLE.split('{exemple}')[0].format(saisie='douze', champ=libelle) in visible
    assert MESSAGE_ERREUR_INTERNE not in visible and 'could not convert' not in visible

def test_r3_le_montant_annuel_illisible_d_un_contrat_est_refuse_en_nommant_le_champ():
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import SaisieIllisible
    import routes.fournisseurs as fournisseurs
    from services.refus_metier import message_pour_utilisateur
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(fournisseurs, 'resoudre_choix', lambda *a, **k: {'statut': 'Actif'})
        with pytest.raises(SaisieIllisible) as info:
            fournisseurs._form_contrat({'montant_annuel_cents': 'douze'})
    assert "« douze » du champ « Montant annuel »" in message_pour_utilisateur(info.value)

@pytest.mark.parametrize('module,champ,attendu', [
    ('routes.gestionnaires', 'forfait_honoraires_centimes', 1250),
    ('routes.gestionnaires', 'taux_honoraires_pct', 12.5),
    ('routes.syndics', 'honoraires_syndic_annuel_centimes', 1250),
    ('routes.fournisseurs', 'montant_annuel_cents', 1250),
], ids=['gestionnaire_forfait', 'gestionnaire_taux', 'syndic', 'contrat'])
@pytest.mark.parametrize('modification', [False, True], ids=['ajouter', 'modifier'])
def test_r3_un_nombre_a_la_virgule_francaise_est_enregistre(monkeypatch, module, champ, attendu, modification):
    """Documentation retirée de la version publique."""
    import importlib
    from db.choix_formulaire import AUCUNE
    mod = importlib.import_module(module)
    monkeypatch.setattr(mod, 'resoudre_choix', lambda *a, **k: {'forme_juridique': '', 'statut': 'Actif'})
    actuel = {champ: 100} if modification else AUCUNE
    formulaire = {champ: '12,50', 'nom': 'Contact fictif'}
    lire = mod._form_contrat if module == 'routes.fournisseurs' else mod._form_to_dict
    assert lire(formulaire, actuel=actuel)[champ] == attendu

CAS_MANDATS = {
    'gestionnaire': ('/biens/BIEN-FICTIF/gestionnaires/lier',
                     {'id_gestionnaire': 'GES-FICTIF', 'date_debut_mandat': '2026-06-01'},
                     'routes.gestionnaires', 'lier_bien_gestionnaire'),
    'syndic': ('/biens/BIEN-FICTIF/syndics/lier',
               {'id_syndic': 'SYN-FICTIF', 'date_debut': '2026-06-01'},
               'routes.syndics', 'lier_bien_syndic'),
}

def _poster_mandat(app_test, monkeypatch, cle, exc):
    url, donnees, module, fonction = CAS_MANDATS[cle]
    monkeypatch.setattr(f'{module}.get_bien', lambda *a: {'id_bien': 'BIEN-FICTIF'})
    monkeypatch.setattr(f'{module}.{fonction}', _lever(exc))
    return app_test.post(url, data=donnees)

@pytest.mark.parametrize('cle', sorted(CAS_MANDATS))
def test_mandat_un_refus_metier_garde_son_texte(app_test, monkeypatch, cle):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = f"Refus fictif du mandat {cle} : indiquez une autre date."
    _poster_mandat(app_test, monkeypatch, cle, RefusMetier(texte))
    assert _annonces(app_test) == [texte]

@pytest.mark.parametrize('cle', sorted(CAS_MANDATS))
def test_mandat_une_erreur_interne_donne_le_message_generique_et_le_detail_au_journal(app_test, monkeypatch, caplog, cle):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    _poster_mandat(app_test, monkeypatch, cle, ValueError(TEMOIN))
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

CAS_SOCIETES = {
    'periodicite': ('periodicite_tva', 'db.tva_periodicite.valider_periodicite_tva',
                    "Périodicité de la TVA inconnue : choisissez mensuelle, trimestrielle, annuelle ou « à renseigner »."),
    'exigibilite': ('exigibilite_tva', 'db.tva_exigibilite.valider_exigibilite_tva',
                    "Exigibilité de la TVA inconnue : choisissez « sur les encaissements », « sur les débits » "
                    "ou « à renseigner »."),
    'capital': ('capital_libere', 'db.is_taux_reduit.valider_capital_libere',
                "Réglage du capital libéré inconnu : choisissez « oui », « non » ou « à renseigner »."),
}

def _poster_societe(app_test, monkeypatch, champ, valeur):
    monkeypatch.setattr('routes.societes.get_societe', lambda *a: {'id_societe': 'SOC-FICTIF', 'nom_societe': 'Société fictive'})
    monkeypatch.setattr('routes.societes._normaliser_mode_suivi_form', lambda *a, **k: 'suivi')
    monkeypatch.setattr('routes.societes.resoudre_choix', lambda *a, **k: {})
    monkeypatch.setattr('routes.societes.valider_date_cloture_exercice', lambda *a: (True, ''))
    monkeypatch.setattr('routes.societes._donnees_form_societe', lambda *a, **k: {})
    monkeypatch.setattr('routes.societes._rendre_fiche', lambda *a, **k: 'PAGE')
    return app_test.post('/societes/SOC-FICTIF/modifier', data={champ: valeur})

@pytest.mark.parametrize('cle', sorted(CAS_SOCIETES))
def test_societe_un_refus_de_reglage_garde_son_texte(app_test, monkeypatch, cle):
    """Documentation retirée de la version publique."""
    champ, _, texte = CAS_SOCIETES[cle]
    _poster_societe(app_test, monkeypatch, champ, 'valeur-hors-liste')
    assert _annonces(app_test) == [texte]

@pytest.mark.parametrize('cle', ['periodicite', 'exigibilite'])
def test_societe_une_erreur_interne_donne_le_message_generique_et_le_detail_au_journal(app_test, monkeypatch, caplog, cle):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    champ, cible, _ = CAS_SOCIETES[cle]
    monkeypatch.setattr(cible, _lever(ValueError(TEMOIN)))
    _poster_societe(app_test, monkeypatch, champ, 'valeur-hors-liste')
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

def _qualifier(app_test, monkeypatch, date_conclusion):
    """Documentation retirée de la version publique."""
    import routes.baux as baux
    pris = {}
    monkeypatch.setattr(baux, 'get_locataire_pour_avis', lambda *a: {'id_locataire': 'LOC-FICTIF'})
    monkeypatch.setattr(baux, 'get_bail_actif', lambda *a: {})
    monkeypatch.setattr(baux, '_fusionner_locataire_et_bail', lambda loc, bail: dict(loc))
    monkeypatch.setattr(baux, 'render_template', lambda modele, **contexte: pris.update(contexte) or 'PAGE')
    monkeypatch.setattr('services.generation_bail.construire_contexte_bail',
                        lambda loc: {'is_parking': False, 'is_commercial': False})
    if date_conclusion is not None:
        monkeypatch.setattr('services.generation_bail.date_conclusion_bail', date_conclusion)
    with app_test.application.test_request_context('/bail/LOC-FICTIF/telecharger'):
        baux._bail_telecharger_inner('LOC-FICTIF')
    return pris

def test_baux_la_date_de_conclusion_absente_garde_son_texte_dans_la_qualification(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    pris = _qualifier(app_test, monkeypatch, None)
    assert pris['erreur'] == "Renseignez une date de conclusion du bail valide avant génération."

def test_baux_une_erreur_interne_de_qualification_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    appels = []

    def _date(loc):
        appels.append(1)
        if len(appels) > 1:
            raise ValueError(TEMOIN)

    pris = _qualifier(app_test, monkeypatch, _date)
    assert pris['erreur'] == MESSAGE_ERREUR_INTERNE
    assert TEMOIN not in str(pris)
    assert TEMOIN in caplog.text

def _importer(app_test, monkeypatch, exc):
    monkeypatch.setattr('routes.baux.get_locataire', lambda *a: {'id_locataire': 'LOC-FICTIF'})
    monkeypatch.setattr('routes.baux._blocage_dpe_import', lambda *a, **k: None)
    monkeypatch.setattr('routes.baux._rendre_fiche', lambda *a, **k: 'PAGE')
    monkeypatch.setattr('routes.baux.importer_bail_ancien', _lever(exc))
    return app_test.post('/locataire/LOC-FICTIF/baux/importer', data={'date_debut': '2026-01-01', 'date_fin': '2026-12-31'})

def _signer(app_test, monkeypatch, exc):
    monkeypatch.setattr('routes.baux.get_bail', lambda *a: {'id_bail': 7, 'id_locataire': 'LOC-FICTIF', 'statut': 'Brouillon'})
    monkeypatch.setattr('routes.baux.get_locataire_pour_avis', lambda *a: {})
    monkeypatch.setattr('routes.baux._acte_neuf', lambda *a: False)
    monkeypatch.setattr('routes.baux.marquer_bail_signe', _lever(exc))
    return app_test.post('/bail/7/signer', data={'date_signature': '2026-06-01'})

@pytest.mark.parametrize('action', [_importer, _signer], ids=['importer', 'signer'])
def test_baux_un_refus_metier_garde_son_texte(app_test, monkeypatch, action):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = "Refus fictif du bail : archivez ou renouvelez le bail existant."
    action(app_test, monkeypatch, RefusMetier(texte))
    assert _annonces(app_test) == [texte]

@pytest.mark.parametrize('action', [_importer, _signer], ids=['importer', 'signer'])
def test_baux_une_erreur_interne_donne_le_message_generique_et_le_detail_au_journal(app_test, monkeypatch, caplog, action):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    action(app_test, monkeypatch, ValueError(TEMOIN))
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

def _classes():
    from db.choix_formulaire import ChoixRefuse
    from db.is_taux_reduit import CapitalLibereRefuse
    return [ChoixRefuse, CapitalLibereRefuse]

@pytest.mark.parametrize('indice', range(2))
def test_les_classes_de_refus_sont_des_refus_metier_et_des_value_error(indice):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    classe = _classes()[indice]
    assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)
    argument = ["Refus fictif de la classe : choisissez une valeur."] if indice == 0 else "Refus fictif de la classe."
    for attrapee in (ValueError, classe, RefusMetier):
        try:
            raise classe(argument)
        except attrapee as exc:
            attendu = argument[0] if indice == 0 else argument
            assert message_pour_utilisateur(exc) == attendu

def _sources():
    """Documentation retirée de la version publique."""
    from db.fournisseurs import add_contrat, add_fournisseur, update_contrat, update_fournisseur
    from db.gestionnaires import insert_gestionnaire, lier_bien_gestionnaire, update_gestionnaire
    from db.is_taux_reduit import valider_capital_libere
    from db.syndics import insert_syndic, lier_bien_syndic, update_syndic
    from db.tva_exigibilite import valider_exigibilite_tva
    from db.tva_periodicite import valider_periodicite_tva
    from routes.gestionnaires import _controler_iban_saisi
    from services.generation_bail import date_conclusion_bail
    return [
        lambda: add_fournisseur({'nom': ''}),
        lambda: update_fournisseur('FRN-FICTIF', {'nom': ''}),
        lambda: add_contrat({}),
        lambda: update_contrat('CTR-FICTIF', {'id_fournisseur': ''}),
        lambda: insert_gestionnaire({'nom': ''}),
        lambda: update_gestionnaire('GES-FICTIF', {'nom': ''}),
        lambda: lier_bien_gestionnaire('BIEN-FICTIF', 'GES-FICTIF', '1900-01-01'),
        lambda: insert_syndic({'nom': ''}),
        lambda: update_syndic('SYN-FICTIF', {'nom': ''}),
        lambda: lier_bien_syndic('BIEN-FICTIF', 'SYN-FICTIF', '1900-01-01'),
        lambda: valider_periodicite_tva('valeur-hors-liste'),
        lambda: valider_exigibilite_tva('valeur-hors-liste'),
        lambda: valider_capital_libere('valeur-hors-liste'),
        lambda: _controler_iban_saisi({'iban': 'FR00 0000 0000'}),
        lambda: date_conclusion_bail({}),
    ]

@pytest.mark.parametrize('indice', range(15))
def test_chaque_refus_source_est_un_refus_metier_avec_son_texte(indice, db_test):
    """Documentation retirée de la version publique."""

    from services.refus_metier import RefusMetier
    with pytest.raises(RefusMetier) as info:
        _sources()[indice]()
    assert isinstance(info.value, ValueError)
    assert info.value.message_utilisateur.strip() and info.value.message_utilisateur == str(info.value)

def _iban_fr_cle_rib_fausse():
    """Documentation retirée de la version publique."""
    bban = '20041010050500013M02607'
    chiffres = ''.join(str(int(c, 36)) for c in bban + 'FR00')
    return f"FR{98 - int(chiffres) % 97:02d}{bban}"

def _temoin_mandat(monkeypatch, module, lien, lectures):
    """Documentation retirée de la version publique."""
    import importlib
    mod = importlib.import_module(module)
    suite = iter(lectures)
    monkeypatch.setattr(mod, 'date_plancher', lambda *a, **k: '2026-01-01')
    monkeypatch.setattr(mod, 'fetchone', lambda *a, **k: next(suite))
    monkeypatch.setattr(mod, 'execute', _lever(AssertionError('rien ne doit être écrit')))
    return lambda: getattr(mod, lien)('BIEN-FICTIF', 'TIERS-FICTIF', '2026-06-01')

def _temoin_contrat(monkeypatch, modification):
    import db.fournisseurs as fournisseurs
    monkeypatch.setattr(fournisseurs, 'fetchone', lambda *a, **k: {'id_fournisseur': 'FRN-FICTIF'})
    monkeypatch.setattr(fournisseurs, 'get_fournisseur', lambda *a, **k: {'id_fournisseur': 'FRN-FICTIF'})
    monkeypatch.setattr(fournisseurs, 'get_contrat', lambda *a, **k: {'statut': 'Actif'})
    monkeypatch.setattr(fournisseurs, 'execute', _lever(AssertionError('rien ne doit être écrit')))
    donnees = {'id_fournisseur': 'FRN-FICTIF', 'id_bien': 'BIEN-FICTIF', 'objet': 'Entretien fictif',
               'statut': 'Statut hors liste'}
    if modification:
        return lambda: fournisseurs.update_contrat('CTR-FICTIF', donnees)
    return lambda: fournisseurs.add_contrat(donnees)

TEMOINS_R3 = {
    'mandat_gestionnaire_existant': (
        lambda mp: _temoin_mandat(mp, 'db.gestionnaires', 'lier_bien_gestionnaire', [{'x': 1}, {'x': 1}, {'x': 1}]),
        "Mandat non créé : un mandat existe déjà pour ce bien, ce gestionnaire et cette date de début."),
    'mandat_syndic_existant': (
        lambda mp: _temoin_mandat(mp, 'db.syndics', 'lier_bien_syndic', [{'x': 1}, {'x': 1}, {'x': 1}]),
        "Mandat non créé : un mandat existe déjà pour ce bien, ce syndic et cette date de début."),
    'bien_introuvable': (
        lambda mp: _temoin_mandat(mp, 'db.gestionnaires', 'lier_bien_gestionnaire', [None]),
        "Ce bien n'existe plus : rechargez la liste des biens."),
    'gestionnaire_introuvable': (
        lambda mp: _temoin_mandat(mp, 'db.gestionnaires', 'lier_bien_gestionnaire', [{'x': 1}, None]),
        "Ce gestionnaire n'existe plus : rechargez la liste des gestionnaires."),
    'syndic_introuvable': (
        lambda mp: _temoin_mandat(mp, 'db.syndics', 'lier_bien_syndic', [{'x': 1}, None]),
        "Ce syndic n'existe plus : rechargez la liste des syndics."),
    'famille_fournisseur_invalide': (
        lambda mp: (lambda: __import__('db.fournisseurs', fromlist=['x']).add_fournisseur(
            {'nom': 'Fournisseur fictif', 'famille': 'Famille hors liste'})),
        "Famille de fournisseur invalide : « Famille hors liste »."),
    'statut_contrat_invalide_ajout': (
        lambda mp: _temoin_contrat(mp, False), "Statut de contrat invalide : « Statut hors liste »."),
    'statut_contrat_invalide_modification': (
        lambda mp: _temoin_contrat(mp, True), "Statut de contrat invalide : « Statut hors liste »."),
    'cle_rib_iban': (
        lambda mp: (lambda: __import__('routes.gestionnaires', fromlist=['x'])._controler_iban_saisi(
            {'iban': _iban_fr_cle_rib_fausse()})),
        "clé RIB incohérente"),
}

@pytest.mark.parametrize('cle', sorted(TEMOINS_R3))
def test_r3_chaque_refus_converti_garde_son_texte(monkeypatch, cle):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    preparer, attendu = TEMOINS_R3[cle]
    appel = preparer(monkeypatch)
    with pytest.raises(ValueError) as info:
        appel()
    assert isinstance(info.value, RefusMetier)
    assert attendu in message_pour_utilisateur(info.value)

def test_le_choix_hors_liste_d_un_fournisseur_garde_son_texte_de_bout_en_bout():
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import ChoixRefuse, LISTES_FOURNISSEURS, resoudre_choix
    from services.refus_metier import RefusMetier
    with pytest.raises(ChoixRefuse) as info:
        resoudre_choix({'famille': 'Famille hors liste'}, LISTES_FOURNISSEURS)
    assert isinstance(info.value, RefusMetier)
    assert "Famille hors liste" in info.value.message_utilisateur

def test_le_chevauchement_de_bail_officiel_est_un_refus_metier():
    """Documentation retirée de la version publique."""
    from db.gestion import _verifier_absence_bail_officiel_chevauchant
    from services.refus_metier import RefusMetier

    class _Resultat:
        @staticmethod
        def fetchall():
            return [{'id_bail': 1, 'date_debut': '2026-01-01', 'date_fin': '2026-12-31', 'statut': 'Signé'}]

    class _Connexion:
        @staticmethod
        def execute(*args, **kwargs):
            return _Resultat()

    with pytest.raises(RefusMetier) as info:
        _verifier_absence_bail_officiel_chevauchant(_Connexion(), 'LOC-FICTIF', '2026-06-01', '2026-07-01')
    assert info.value.message_utilisateur == (
        "Un bail officiel couvre déjà cette période pour ce locataire. "
        "Archivez ou renouvelez le bail existant avant d'en valider un autre.")

@pytest.mark.parametrize('fichier,fonctions', [
    ('routes/fournisseurs.py', {'fournisseurs_ajouter', 'fournisseurs_modifier', 'contrats_ajouter', 'contrats_modifier'}),
    ('routes/gestionnaires.py', {'gestionnaires_ajouter', 'gestionnaires_modifier', 'biens_gestionnaires_lier'}),
    ('routes/syndics.py', {'syndics_ajouter', 'syndics_modifier', 'biens_syndics_lier'}),
    ('routes/societes.py', {'societes_modifier'}),
    ('routes/baux.py', {'_bail_telecharger_inner', 'baux_importer', 'bail_signer'}),
])
def test_aucun_texte_d_exception_dans_les_fonctions_du_lot(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []

@pytest.mark.parametrize('saisie', ['-5', '1_5', '1e2', 'inf', 'nan'])
def test_r4_un_taux_que_float_lirait_mais_qui_n_est_pas_un_pourcentage_ecrit_est_refuse(saisie):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import MSG_NOMBRE_ILLISIBLE, MSG_NOMBRE_NEGATIF, SaisieIllisible, taux_saisi
    with pytest.raises(SaisieIllisible) as info:
        taux_saisi({'taux_honoraires_pct': saisie}, 'taux_honoraires_pct', 'Taux honoraires (%)')
    if saisie == '-5':
        assert str(info.value) == MSG_NOMBRE_NEGATIF.format(saisie=saisie, champ='Taux honoraires (%)')
    else:
        assert str(info.value) == MSG_NOMBRE_ILLISIBLE.format(saisie=saisie, champ='Taux honoraires (%)', exemple='7 ou 7,5')

@pytest.mark.parametrize('saisie', ['250', '100,01'])
def test_r4_un_taux_au_dela_de_100_est_refuse(saisie):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import MSG_TAUX_HORS_BORNES, SaisieIllisible, taux_saisi
    with pytest.raises(SaisieIllisible) as info:
        taux_saisi({'taux_honoraires_pct': saisie}, 'taux_honoraires_pct', 'Taux honoraires (%)')
    assert str(info.value) == MSG_TAUX_HORS_BORNES.format(saisie=saisie, champ='Taux honoraires (%)')

@pytest.mark.parametrize('saisie,attendu', [('7,5', 7.5), ('7.5', 7.5), ('0', 0.0), ('100', 100.0), (' 12 ', 12.0), ('', 0.0)])
def test_r4_un_taux_ecrit_par_le_bailleur_est_lu(saisie, attendu):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import taux_saisi
    assert taux_saisi({'taux_honoraires_pct': saisie}, 'taux_honoraires_pct', 'Taux honoraires (%)') == attendu

def test_r4_le_taux_250_est_refuse_a_l_ecran_et_rien_n_est_ecrit(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import MSG_TAUX_HORS_BORNES
    monkeypatch.setattr('routes.gestionnaires.insert_gestionnaire', _lever(AssertionError('ne doit pas être appelée')))
    reponse = app_test.post('/gestionnaires/ajouter', data={'nom': 'Gestionnaire fictif', 'taux_honoraires_pct': '250'})
    assert MSG_TAUX_HORS_BORNES.format(saisie='250', champ='Taux honoraires (%)') in _visible(app_test, reponse)

def test_r4_un_montant_negatif_est_refuse_en_nommant_le_champ():
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import MSG_NOMBRE_NEGATIF, SaisieIllisible, centimes_saisis
    with pytest.raises(SaisieIllisible) as info:
        centimes_saisis({'forfait': '-5'}, 'forfait', 'Forfait honoraires (€/mois)')

    assert str(info.value) == MSG_NOMBRE_NEGATIF.format(saisie='-5', champ='Forfait honoraires (€/mois)')
