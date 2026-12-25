"""Documentation retirée de la version publique."""
import logging
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest

from tests.test_sec_codeql_6a import _appels_str_de_l_exception

APP = Path(__file__).resolve().parent.parent
TEMOIN = "détail interne témoin C:/chemin/fictif"
TEXTE_INDICE_ILLISIBLE = ('Indice refusé : complétez territoire, trimestre, année, valeur, publication, lien INSEE et '
                          'vérification.')
MODULE = 'routes.locatif.revisions'

def _lever(exc):
    def _fonction(*args, **kwargs):
        raise exc
    return _fonction

def _annonces(app):
    with app.session_transaction() as session:
        return [texte for _, texte in session.get('_flashes', [])]

class _Rien:
    """Documentation retirée de la version publique."""

    @staticmethod
    def fetchone():
        return None

    @staticmethod
    def fetchall():
        return []

class _ConnexionVide:
    @staticmethod
    def execute(*args, **kwargs):
        return _Rien()

def _preparer_indice(monkeypatch, exc):
    monkeypatch.setattr(f'{MODULE}._enregistrer_indice_verifie', _lever(exc))

def test_modale_indice_un_refus_metier_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = "Refus fictif de la modale : corrigez l'indice puis recommencez."
    _preparer_indice(monkeypatch, RefusMetier(texte))
    app_test.post('/revision/indice-verifie', data={})
    assert _annonces(app_test) == [texte]

def test_modale_indice_le_refus_de_la_source_garde_son_texte(app_test):
    """Documentation retirée de la version publique."""
    donnees = {'territoire': 'continental', 'trimestre': 'T1', 'annee': '2020', 'valeur': '140,5',
               'publie_le': '2020-09-01', 'source': 'https://www.insee.fr/fr/fictif', 'verifie': '0'}
    app_test.post('/revision/indice-verifie', data=donnees)
    assert _annonces(app_test) == ['Indice refusé : complétez territoire, publication et vérification INSEE.']

def test_modale_indice_une_saisie_illisible_nomme_son_champ(app_test):
    """Documentation retirée de la version publique."""
    app_test.post('/revision/indice-verifie', data={'annee': 'abc'})
    assert _annonces(app_test) == ['Indice refusé : année illisible.']

def test_modale_indice_une_erreur_interne_donne_le_texte_fixe_et_le_detail_au_journal(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    _preparer_indice(monkeypatch, ValueError(TEMOIN))
    with caplog.at_level(logging.WARNING):
        app_test.post('/revision/indice-verifie', data={})
    annonces = _annonces(app_test)
    assert annonces == [TEXTE_INDICE_ILLISIBLE]
    assert TEMOIN not in ' '.join(annonces)
    assert TEMOIN in caplog.text

def test_modale_indice_un_valueerror_qui_commence_par_indice_refuse_n_est_plus_montre(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    piege = f"Indice refusé : {TEMOIN}"
    _preparer_indice(monkeypatch, ValueError(piege))
    with caplog.at_level(logging.WARNING):
        app_test.post('/revision/indice-verifie', data={})
    assert _annonces(app_test) == [TEXTE_INDICE_ILLISIBLE]
    assert TEMOIN in caplog.text

def _preparer_references_irl(monkeypatch):
    monkeypatch.setattr(f'{MODULE}.get_locataire_pour_avis',
                        lambda *a: {'id_locataire': 'LA', 'date_dernier_renouvellement': '', 'date_expiration_bail': '',
                                    'date_entree_bail': ''})
    monkeypatch.setattr(f'{MODULE}._est_habitation_irl', lambda *a: True)
    monkeypatch.setattr(f'{MODULE}.render_template', lambda *a, **k: 'page')

def test_references_irl_un_refus_metier_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    _preparer_references_irl(monkeypatch)
    texte = 'Refus fictif des références : complétez la série.'
    _preparer_indice(monkeypatch, RefusMetier(texte))
    app_test.post('/revision/LA/references', data={'operation': 'indice'})
    assert _annonces(app_test) == [texte]

def test_references_irl_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    _preparer_references_irl(monkeypatch)
    _preparer_indice(monkeypatch, ValueError(TEMOIN))
    with caplog.at_level(logging.WARNING):
        app_test.post('/revision/LA/references', data={'operation': 'indice'})
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('champ,valeur,attendu', [
    ('territoire', 'zzz', 'Territoire invalide.'),
    ('trimestre', 'T9', 'Trimestre invalide.'),
])
def test_references_irl_un_champ_hors_liste_garde_son_texte(app_test, monkeypatch, champ, valeur, attendu):
    """Documentation retirée de la version publique."""
    _preparer_references_irl(monkeypatch)
    app_test.post('/revision/LA/references', data={champ: valeur})
    assert _annonces(app_test) == [attendu]

def test_references_irl_une_annee_illisible_nomme_son_champ(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _preparer_references_irl(monkeypatch)
    app_test.post('/revision/LA/references', data={'premiere_annee_indice': 'abc'})
    annonces = _annonces(app_test)
    assert len(annonces) == 1
    assert "Année du nouvel indice pour cette première échéance" in annonces[0]
    assert 'invalid literal' not in annonces[0]

@pytest.mark.parametrize('champ,libelle', [
    ('premiere_echeance', 'Première échéance annuelle prévue au bail'),
    ('date_contrat_regime', 'Date de conclusion ou de dernière reconduction'),
    ('date_demande', 'Date de demande effectivement adressée au locataire'),
])
def test_references_irl_une_date_illisible_nomme_son_champ(app_test, monkeypatch, champ, libelle):
    """Documentation retirée de la version publique."""
    _preparer_references_irl(monkeypatch)
    app_test.post('/revision/LA/references', data={champ: 'pas-une-date'})
    annonces = _annonces(app_test)
    assert len(annonces) == 1
    assert libelle in annonces[0]
    assert 'Invalid isoformat' not in annonces[0]

@pytest.mark.parametrize('champ,libelle', [
    ('premiere_echeance', 'Première échéance annuelle prévue au bail'),
    ('date_contrat_regime', 'Date de conclusion ou de dernière reconduction / renouvellement du contrat'),
    ('date_demande', 'Date de demande effectivement adressée au locataire'),
])
def test_references_irl_une_date_non_canonique_nomme_son_champ(app_test, monkeypatch, champ, libelle):
    """Documentation retirée de la version publique."""
    _preparer_references_irl(monkeypatch)
    app_test.post('/revision/LA/references', data={champ: '20270115'})
    annonces = _annonces(app_test)
    assert annonces == [f'{libelle} : saisissez une date valide (AAAA-MM-JJ).'], annonces

def _preparer_references_commerciales(monkeypatch):
    from db import indexation_commerciale as ic
    monkeypatch.setattr(f'{MODULE}.get_locataire_pour_avis', lambda *a: {'id_locataire': 'LA'})
    monkeypatch.setattr(f'{MODULE}._bail_commercial', lambda *a: True)
    monkeypatch.setattr(f'{MODULE}.render_template', lambda *a, **k: 'page')
    monkeypatch.setattr(ic, 'lire_references', lambda *a, **k: None)
    monkeypatch.setattr(ic, 'echeances_pme_avec_statut', lambda *a, **k: [])
    monkeypatch.setattr(ic, 'documents_du_locataire', lambda *a, **k: [])
    monkeypatch.setattr(ic, 'lire_serie', lambda *a, **k: [])
    monkeypatch.setattr(ic, 'champs_formulaire', lambda *a, **k: {})
    monkeypatch.setattr(ic, 'triennale_pme_a_preciser', lambda *a, **k: False)

def test_references_commerciales_un_refus_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    _preparer_references_commerciales(monkeypatch)
    texte = 'Refus fictif des références commerciales : choisissez dans la liste.'
    monkeypatch.setattr(ic, 'valider_references', _lever(ic.ReferencesInvalides(texte)))
    app_test.post('/revision/LA/references-commerciales', data={})
    assert _annonces(app_test) == [texte]

def test_references_commerciales_le_vrai_refus_de_la_source_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _preparer_references_commerciales(monkeypatch)
    app_test.post('/revision/LA/references-commerciales', data={})
    assert _annonces(app_test) == ["Type d'indexation : choisissez dans la liste."]

def _preparer_renouvellement(monkeypatch, exc):
    monkeypatch.setattr(f'{MODULE}.renouveler_bail_tacite', _lever(exc))

def test_renouvellement_un_refus_metier_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = 'Refus fictif du renouvellement : le bail expire plus tard.'
    _preparer_renouvellement(monkeypatch, RefusMetier(texte))
    app_test.post('/renouvellement/LA/appliquer')
    assert _annonces(app_test) == [texte]

def test_renouvellement_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    _preparer_renouvellement(monkeypatch, ValueError(TEMOIN))
    with caplog.at_level(logging.WARNING):
        app_test.post('/renouvellement/LA/appliquer')
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

def _preparer_renouvellement_tous(monkeypatch, exc):
    import db.gestion
    monkeypatch.setattr(f'{MODULE}.get_baux_a_renouveler',
                        lambda **k: [{'statut_renouvellement': 'expiré', 'id_locataire': 'LA',
                                      'identite_complete': 'Locataire fictif'}])
    monkeypatch.setattr(db.gestion, '_aujourdhui_reconduction', lambda: date(2026, 12, 18))
    monkeypatch.setattr(f'{MODULE}.renouveler_bail_tacite', _lever(exc))

def test_renouvellement_tous_un_refus_metier_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = 'Refus fictif du renouvellement collectif : congé enregistré.'
    _preparer_renouvellement_tous(monkeypatch, RefusMetier(texte))
    app_test.post('/renouvellement/appliquer-tous')
    assert f'Locataire fictif : {texte}' in _annonces(app_test)

def test_renouvellement_tous_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    _preparer_renouvellement_tous(monkeypatch, ValueError(TEMOIN))
    with caplog.at_level(logging.WARNING):
        app_test.post('/renouvellement/appliquer-tous')
    annonces = _annonces(app_test)
    assert f'Locataire fictif : {MESSAGE_ERREUR_INTERNE}' in annonces
    assert TEMOIN not in ' '.join(annonces)
    assert TEMOIN in caplog.text

def _poster_appliquer_tous(app_test, monkeypatch, exc):
    vus = {}

    def _rendre(gabarit, **kwargs):
        vus.update(kwargs)
        return 'page'

    monkeypatch.setattr(f'{MODULE}.get_revision_locataires',
                        lambda *a, **k: [{'id_locataire': 'LA', 'identite': 'Locataire fictif', 'nouveau_loyer': 1,
                                          'revision_forclose': False, 'is_commercial': False,
                                          'regime_location': 'Vide'}])
    monkeypatch.setattr(f'{MODULE}._appliquer_irl_habitation', _lever(exc))
    monkeypatch.setattr(f'{MODULE}.render_operations', _rendre)
    app_test.post('/revision/appliquer-tous', data={'ids': ['LA'], 'irl_empreinte_LA': 'empreinte-fictive'})
    return vus['resultats']

def test_appliquer_tous_un_refus_metier_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = 'Refus fictif de la révision collective : rechargez la révision.'
    resultats = _poster_appliquer_tous(app_test, monkeypatch, RefusMetier(texte))
    assert [r['erreur'] for r in resultats] == [texte]

def test_appliquer_tous_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    with caplog.at_level(logging.WARNING):
        resultats = _poster_appliquer_tous(app_test, monkeypatch, ValueError(TEMOIN))
    assert [r['erreur'] for r in resultats] == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

def test_appliquer_tous_une_panne_de_base_garde_le_texte_fixe(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import sqlite3
    with caplog.at_level(logging.WARNING):
        resultats = _poster_appliquer_tous(app_test, monkeypatch, sqlite3.OperationalError(TEMOIN))
    assert [r['erreur'] for r in resultats] == [
        'Échec technique : révision non enregistrée. Rechargez avant de réessayer.']
    assert TEMOIN in caplog.text

def _poster_appliquer_un(app_test, monkeypatch, exc):
    monkeypatch.setattr(f'{MODULE}._est_habitation_irl', lambda *a: True)
    monkeypatch.setattr(f'{MODULE}._appliquer_irl_habitation', _lever(exc))
    return app_test.post('/revision/LA/appliquer', data={'irl_empreinte': 'empreinte-fictive'})

def test_appliquer_un_refus_metier_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = "Refus fictif de l'application : l'aperçu a changé."
    _poster_appliquer_un(app_test, monkeypatch, RefusMetier(texte))
    assert _annonces(app_test) == [texte]

def test_appliquer_un_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    with caplog.at_level(logging.WARNING):
        _poster_appliquer_un(app_test, monkeypatch, ValueError(TEMOIN))
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

def _preparer_lettre(monkeypatch, exc):
    import pdf_service
    monkeypatch.setattr(f'{MODULE}.get_locataire_pour_avis', lambda *a: {'identite_complete': 'Locataire fictif'})
    monkeypatch.setattr(f'{MODULE}._bail_commercial', lambda *a: False)
    monkeypatch.setattr(f'{MODULE}._donnees_lettre_irl', _lever(exc))
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'moteur-fictif')

@pytest.mark.parametrize('url', ['/revision/LA/lettre', '/revision/LA/pdf'])
def test_lettre_un_refus_metier_garde_son_texte(app_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = 'Refus fictif de la lettre : complétez les références.'
    _preparer_lettre(monkeypatch, RefusMetier(texte))
    app_test.get(url)
    assert _annonces(app_test) == [texte]

@pytest.mark.parametrize('url', ['/revision/LA/lettre', '/revision/LA/pdf'])
def test_lettre_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog, url):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    _preparer_lettre(monkeypatch, ValueError(TEMOIN))
    with caplog.at_level(logging.WARNING):
        app_test.get(url)
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

def _poster_revision_manuelle(app_test, monkeypatch, exc):
    import db.revision_irl
    monkeypatch.setattr(f'{MODULE}.get_locataires', lambda *a, **k: [])
    monkeypatch.setattr(f'{MODULE}.get_indices_irl', lambda *a, **k: [])
    monkeypatch.setattr(db.revision_irl, 'indices_pour_saisie_manuelle', lambda *a, **k: [])
    monkeypatch.setattr(f'{MODULE}._bail_commercial', lambda *a: False)
    monkeypatch.setattr(f'{MODULE}._bail_mobilite', lambda *a: False)
    monkeypatch.setattr(f'{MODULE}.fetchone', lambda *a, **k: None)
    monkeypatch.setattr(f'{MODULE}.render_operations', lambda *a, **k: 'page')
    monkeypatch.setattr(f'{MODULE}._enregistrer_revision_atomique', _lever(exc))
    app_test.post('/revision/manuelle', data={'id_locataire': 'LA', 'nouveau_loyer': '450,00',
                                              'date_revision': '2026-12-01', 'soumission_revision': 'a' * 32})

def test_revision_manuelle_un_refus_de_soumission_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from routes.locatif.revisions import RefusSoumissionRevision
    texte = 'Refus fictif de la soumission : ouvrez un nouveau formulaire.'
    _poster_revision_manuelle(app_test, monkeypatch, RefusSoumissionRevision(texte))
    assert texte in _annonces(app_test)

def test_revision_manuelle_une_erreur_interne_n_est_pas_montree(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    with caplog.at_level(logging.WARNING):
        _poster_revision_manuelle(app_test, monkeypatch, ValueError(TEMOIN))
    assert TEMOIN not in ' '.join(_annonces(app_test))

def _classes_de_refus():
    from db.indexation_commerciale import IndiceRefuse, ReferencesInvalides, RefusRevisionCommerciale
    from db.revision_irl import RefusGelDpe
    from routes.locatif.revisions import RefusSoumissionRevision
    return [ReferencesInvalides, IndiceRefuse, RefusRevisionCommerciale, RefusGelDpe, RefusSoumissionRevision]

@pytest.mark.parametrize('indice', range(5))
def test_les_classes_de_refus_sont_des_refus_metier_et_des_value_error(indice):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    classe = _classes_de_refus()[indice]
    assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)
    assert classe('Texte fictif.').message_utilisateur == 'Texte fictif.'

def _sources():
    from db import gestion, indexation_commerciale as ic, revision_irl
    from routes.locatif.revisions import _enregistrer_indice_verifie
    source_complete = {'territoire': 'continental', 'trimestre': 'T1', 'annee': '2020', 'valeur': '140,5',
                       'publie_le': '2020-09-01', 'source': 'https://www.insee.fr/fr/fictif', 'verifie': '0'}
    base_triennale = {'type_indexation': 'triennale_L145-38', 'indice': 'ILC', 'trimestre': 'T1',
                      'base_trimestre': 'T1', 'base_annee': '2020'}
    fiche = {'statut_locataire': 'Actif', 'date_conge_bailleur': '', 'date_conge_locataire': '',
             'renouvellement_tacite': 1}
    return [
        lambda: _enregistrer_indice_verifie(dict(source_complete)),
        lambda: _enregistrer_indice_verifie({'annee': 'abc'}),
        lambda: _enregistrer_indice_verifie(dict(source_complete, annee='2020', publie_le='')),
        lambda: revision_irl.valider_dates_bail('', '', '2026-01-01', '', '', date(2026, 12, 1)),
        lambda: revision_irl._jour('x', 'libellé fictif'),
        lambda: revision_irl.calculer_revision(_ConnexionVide(), 'LOC-FICTIF'),
        lambda: ic._decimal_exact('abc', 'Nom fictif'),
        lambda: ic._decimal_exact('0', 'Nom fictif'),
        lambda: ic._decimal_exact('1,234', 'Nom fictif'),
        lambda: ic.enregistrer_indice_verifie(None, {}),
        lambda: ic.valider_references({}),
        lambda: ic.valider_references(dict(base_triennale, base_valeur='abc')),
        lambda: gestion._refuser_si_fiche_non_reconductible(dict(fiche, statut_locataire='Sorti')),
        lambda: gestion._refuser_si_fiche_non_reconductible(dict(fiche, date_conge_bailleur='2026-01-01')),
        lambda: gestion._refuser_si_fiche_non_reconductible(dict(fiche, renouvellement_tacite=0)),
    ]

@pytest.mark.parametrize('indice', range(15))
def test_chaque_refus_source_est_un_refus_metier_avec_son_texte(indice):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    with pytest.raises(RefusMetier) as info:
        _sources()[indice]()
    assert isinstance(info.value, ValueError)
    assert info.value.message_utilisateur.strip() and info.value.message_utilisateur == str(info.value)

def test_appliquer_revision_les_deux_refus_sont_des_refus_metier(monkeypatch):
    """Documentation retirée de la version publique."""
    from db import revision_irl
    from services.refus_metier import RefusMetier
    monkeypatch.setattr(revision_irl, 'calculer_revision',
                        lambda *a, **k: {'empreinte': 'e1', 'ancien_loyer': 1, 'nouveau_loyer': 1})
    with pytest.raises(RefusMetier) as absent:
        revision_irl.appliquer_revision(_ConnexionVide(), 'LOC-FICTIF', '')
    assert absent.value.message_utilisateur.startswith('À vérifier : aperçu absent ou modifié')
    with pytest.raises(RefusMetier) as inchange:
        revision_irl.appliquer_revision(_ConnexionVide(), 'LOC-FICTIF', 'e1')
    assert inchange.value.message_utilisateur == 'Aucune variation à appliquer.'

@contextmanager
def _contexte_base_fictive(loc, bien):
    class _Ligne:
        def __init__(self, ligne):
            self._ligne = ligne

        def fetchone(self):
            return self._ligne

    class _Connexion:
        def __init__(self):
            self.appels = 0

        def execute(self, *args, **kwargs):
            self.appels += 1
            return _Ligne(loc if self.appels == 1 else bien)

    yield _Connexion()

@pytest.mark.parametrize('duree,motif,attendu', [
    (0, 'Motif fictif de refus : la reconduction est exclue.', 'Motif fictif de refus : la reconduction est exclue.'),
    (3, '', 'Reconduction tacite impossible avant le terme : le bail expire le'),
])
def test_renouvellement_les_refus_du_geste_sont_des_refus_metier(monkeypatch, duree, motif, attendu):
    """Documentation retirée de la version publique."""
    from db import gestion
    from services.refus_metier import RefusMetier
    loc = {'id_bien_affecte': 'BIEN-FICTIF', 'date_expiration_bail': '2027-12-31', 'date_entree_bail': '2020-01-01'}
    bien = {'regime_location': 'Vide', 'forme_juridique': '', 'id_societe': None, 'dpe_classe': ''}
    monkeypatch.setattr(gestion, 'get_db_context', lambda **k: _contexte_base_fictive(loc, bien))
    monkeypatch.setattr(gestion, '_aujourdhui_reconduction', lambda: date(2026, 12, 18))
    monkeypatch.setattr(gestion, '_refuser_si_fiche_non_reconductible', lambda l: None)
    monkeypatch.setattr(gestion, 'duree_reconduction_tacite', lambda *a, **k: (duree, motif))
    with pytest.raises(RefusMetier) as info:
        gestion.renouveler_bail_tacite('LOC-FICTIF')
    assert info.value.message_utilisateur.startswith(attendu)

def _apercu(monkeypatch, exc):
    from db import revision_irl
    monkeypatch.setattr(revision_irl, 'calculer_revision', _lever(exc))
    ligne = {'id_locataire': 'LA', 'is_commercial': False, 'regime_location': 'Vide'}
    revision_irl.enrichir_apercu(_ConnexionVide(), ligne)
    return ligne

def test_apercu_un_refus_metier_garde_son_texte(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = 'À vérifier : refus fictif de l’aperçu.'
    assert _apercu(monkeypatch, RefusMetier(texte))['irl_motif'] == texte

def test_apercu_une_erreur_interne_donne_le_message_generique(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    with caplog.at_level(logging.WARNING):
        ligne = _apercu(monkeypatch, ValueError(TEMOIN))
    assert ligne['irl_motif'] == MESSAGE_ERREUR_INTERNE
    assert TEMOIN in caplog.text

def test_apercu_le_gel_dpe_garde_son_texte_et_son_drapeau(monkeypatch):
    """Documentation retirée de la version publique."""
    from db.revision_irl import RefusGelDpe
    texte = 'Indexation automatique refusée : refus fictif du gel.'
    ligne = _apercu(monkeypatch, RefusGelDpe(texte))
    assert ligne['irl_motif'] == texte and ligne['dpe_gel_bloque'] is True

def test_indice_commercial_un_refus_de_valeur_garde_son_texte():
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    form = {'verifie': '1', 'indice': 'ILC', 'trimestre': 'T1', 'annee': '2020', 'valeur': 'abc'}
    with pytest.raises(ic.IndiceRefuse) as info:
        ic.enregistrer_indice_verifie(None, form)
    assert info.value.message_utilisateur == 'Indice refusé : Valeur : valeur illisible.'

def test_indice_commercial_une_erreur_interne_donne_le_message_generique(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    monkeypatch.setattr(ic, '_decimal_exact', _lever(ValueError(TEMOIN)))
    form = {'verifie': '1', 'indice': 'ILC', 'trimestre': 'T1', 'annee': '2020', 'valeur': '1'}
    with caplog.at_level(logging.WARNING):
        with pytest.raises(ic.IndiceRefuse) as info:
            ic.enregistrer_indice_verifie(None, form)
    assert TEMOIN not in info.value.message_utilisateur and MESSAGE_ERREUR_INTERNE in info.value.message_utilisateur
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('champ,valeurs', [
    ('base_valeur', {}),
    ('plafond_contractuel_pct', {'base_valeur': '100', 'unite_loyer': 'mois', 'loyer_base': '1000'}),
])
def test_references_commerciales_un_refus_de_valeur_garde_son_texte_de_la_source(champ, valeurs):
    """Documentation retirée de la version publique."""
    from db import indexation_commerciale as ic
    form = {'type_indexation': 'triennale_L145-38', 'indice': 'ILC', 'trimestre': 'T1', 'base_trimestre': 'T1',
            'base_annee': '2020', 'base_valeur': 'abc', **valeurs, champ: 'abc'}
    with pytest.raises(ic.ReferencesInvalides) as info:
        ic.valider_references(form)
    nom = 'Indice de base' if champ == 'base_valeur' else 'Plafond contractuel de hausse'
    assert info.value.message_utilisateur == f'{nom} : valeur illisible.'

@pytest.mark.parametrize('champ,nom,valeurs', [
    ('base_valeur', 'Indice de base', {}),
    ('plafond_contractuel_pct', 'Plafond contractuel de hausse',
     {'base_valeur': '100', 'unite_loyer': 'mois', 'loyer_base': '1000'}),
])
def test_references_commerciales_une_erreur_interne_donne_le_message_generique(monkeypatch, caplog, champ, nom, valeurs):
    """Documentation retirée de la version publique."""
    from decimal import Decimal
    from db import indexation_commerciale as ic
    from services.refus_metier import MESSAGE_ERREUR_INTERNE

    def _decimal(texte, libelle, decimales=2):
        if libelle == nom:
            raise ValueError(TEMOIN)
        return Decimal('100')

    monkeypatch.setattr(ic, '_decimal_exact', _decimal)
    form = {'type_indexation': 'triennale_L145-38', 'indice': 'ILC', 'trimestre': 'T1', 'base_trimestre': 'T1',
            'base_annee': '2020', 'base_valeur': '100', **valeurs, champ: '1'}
    with caplog.at_level(logging.WARNING):
        with pytest.raises(ic.ReferencesInvalides) as info:
            ic.valider_references(form)
    assert info.value.message_utilisateur == MESSAGE_ERREUR_INTERNE
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('fichier,fonctions', [
    ('routes/locatif/revisions.py', {
        'revision_indice_verifie', 'revision_references_irl', 'revision_references_commerciales',
        'renouvellement_appliquer', 'renouvellement_appliquer_tous', 'revision_appliquer_tous', 'revision_manuelle',
        'revision_appliquer_new', 'revision_lettre_apercu', 'revision_lettre_pdf'}),
    ('db/revision_irl.py', {'enrichir_apercu'}),
    ('db/indexation_commerciale.py', {'enregistrer_indice_verifie', 'valider_references'}),
    ('routes/locatif/indices.py', {'indice_commercial_verifie'}),
])
def test_aucun_texte_d_exception_dans_les_fonctions_du_lot(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []

FONCTIONS_A_REFUS_TYPES = [
    ('db/revision_irl.py', ('calculer_revision', 'valider_dates_bail', '_jour', 'appliquer_revision')),
    ('db/indexation_commerciale.py', ('_decimal_exact', 'enregistrer_indice_verifie')),
    ('routes/locatif/revisions.py', ('_enregistrer_indice_verifie',)),
    ('db/gestion.py', ('renouveler_bail_tacite', '_refuser_si_fiche_non_reconductible')),
]

@pytest.mark.parametrize('fichier,fonctions', FONCTIONS_A_REFUS_TYPES)
def test_r1_aucun_valueerror_nu_dans_les_fonctions_dont_le_refus_est_montre(fichier, fonctions):
    """Documentation retirée de la version publique."""
    import ast
    arbre = ast.parse((APP / fichier).read_text(encoding='utf-8'))
    trouvees, nus = set(), []
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)) and noeud.name in fonctions:
            trouvees.add(noeud.name)
            nus += [(noeud.name, r.lineno) for r in ast.walk(noeud) if isinstance(r, ast.Raise) and isinstance(r.exc, ast.Call)
                    and isinstance(r.exc.func, ast.Name) and r.exc.func.id == 'ValueError']
    assert trouvees == set(fonctions), sorted(set(fonctions) - trouvees)
    assert nus == []
