"""Documentation retirée de la version publique."""
import io
import json
from pathlib import Path

import pytest

from tests.test_sec_codeql_6a import _appels_str_de_l_exception

APP = Path(__file__).resolve().parent.parent
TEMOIN = "détail interne témoin C:/chemin/fictif"
SOCIETE = 'SOC-FICTIF'
ENTETES_NAV = {'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'requete-7a', 'X-Nav-Formulaire': 'formulaire-7a'}

def _classes():
    from db.constats_charges import ConstatInvalide
    from db.fonds_travaux_copro import PartFondsInvalide, ReponseFondsInvalide
    from db.loyers import RefusRapprochementManuel
    from services.comptes_exercices import RefusExercice
    return [ConstatInvalide, PartFondsInvalide, ReponseFondsInvalide, RefusRapprochementManuel, RefusExercice]

@pytest.mark.parametrize('indice', range(5))
def test_chaque_classe_de_refus_est_un_refus_metier_et_un_value_error(indice):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    classe = _classes()[indice]
    assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)
    texte = "Refus fictif de la classe : saisissez une valeur valide."
    for attrapee in (ValueError, classe, RefusMetier):
        try:
            raise classe(texte)
        except attrapee as exc:
            assert exc.message_utilisateur == str(exc) == message_pour_utilisateur(exc) == texte

def test_la_regle_unique_ne_montre_pas_le_texte_d_un_value_error_ordinaire():
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE, message_pour_utilisateur
    assert message_pour_utilisateur(ValueError(TEMOIN)) == MESSAGE_ERREUR_INTERNE

def test_valider_exercice_refus_sans_base_gardent_leur_texte():
    """Documentation retirée de la version publique."""
    from services.comptes_exercices import RefusExercice, valider_exercice_comptable
    cas = [
        (('', '2026-01-01', '2026-12-31'), {}, "id_societe obligatoire"),
        ((SOCIETE, 'pas-une-date', '2026-12-31'), {}, "date_debut doit etre une date ISO YYYY-MM-DD"),
        ((SOCIETE, '2026-01-01', 'pas-une-date'), {}, "date_fin doit etre une date ISO YYYY-MM-DD"),
        ((SOCIETE, '2026-12-31', '2026-01-01'), {}, "date_debut doit etre inferieure ou egale a date_fin"),
        ((SOCIETE, '2026-01-01', '2026-12-31'), {'statut': 'inconnu'}, "statut exercice invalide"),
    ]
    for args, options, texte in cas:
        with pytest.raises(RefusExercice) as info:
            valider_exercice_comptable(*args, **options)
        assert info.value.message_utilisateur == texte

def test_valider_exercice_refus_de_cloture_de_contradiction_et_de_chevauchement(monkeypatch):
    """Documentation retirée de la version publique."""
    import services.comptes_exercices as module
    from services.comptes_exercices import RefusExercice, valider_exercice_comptable
    monkeypatch.setattr(module, '_refus_cloture_sans_enregistrement', lambda *a: "Refus fictif de clôture.")
    with pytest.raises(RefusExercice) as info:
        valider_exercice_comptable(SOCIETE, '2026-01-01', '2026-12-31', statut='clos')
    assert info.value.message_utilisateur == "Refus fictif de clôture."
    monkeypatch.setattr(module, '_contradiction_avec_la_cloture', lambda *a: "Refus fictif de contradiction.")
    with pytest.raises(RefusExercice) as info:
        valider_exercice_comptable(SOCIETE, '2026-01-01', '2026-12-31')
    assert info.value.message_utilisateur == "Refus fictif de contradiction."
    monkeypatch.setattr(module, '_contradiction_avec_la_cloture', lambda *a: None)
    monkeypatch.setattr(module, 'detecter_chevauchements_exercice', lambda *a: [{'id_exercice': 'EX-FICTIF'}])
    with pytest.raises(RefusExercice) as info:
        valider_exercice_comptable(SOCIETE, '2026-01-01', '2026-12-31')
    assert info.value.message_utilisateur == "exercice comptable chevauchant"

def test_modifier_exercice_refus_d_identifiant_gardent_leur_texte():
    """Documentation retirée de la version publique."""
    from services.comptes_exercices import RefusExercice, modifier_exercice_comptable
    with pytest.raises(RefusExercice) as info:
        modifier_exercice_comptable('', 'EX-FICTIF', '2026-01-01', '2026-12-31', 'ouvert')
    assert info.value.message_utilisateur == "id_societe obligatoire"
    with pytest.raises(RefusExercice) as info:
        modifier_exercice_comptable(SOCIETE, '', '2026-01-01', '2026-12-31', 'ouvert')
    assert info.value.message_utilisateur == "id_exercice obligatoire"

class _ConnexionVerrou:
    """Documentation retirée de la version publique."""

    def __init__(self, erreur):
        self.erreur = erreur
        self.appels = 0

    def execute(self, *args, **kwargs):
        self.appels += 1
        if self.appels == 1:
            class _Ligne:
                @staticmethod
                def fetchone():
                    return {'id_exercice': 'EX-FICTIF', 'id_societe': 'SOC-FICTIVE'}
            return _Ligne()
        raise self.erreur

def _modifier_avec_verrou(monkeypatch, erreur):
    import contextlib
    import services.comptes_exercices as ce
    connexion = _ConnexionVerrou(erreur)
    monkeypatch.setattr(ce, 'valider_exercice_comptable', lambda **kwargs: None)
    monkeypatch.setattr(ce, 'get_db_context', lambda commit=False: contextlib.nullcontext(connexion))
    ce.modifier_exercice_comptable('SOC-FICTIVE', 'EX-FICTIF', '2026-01-01', '2026-12-31', 'Ouvert')

VERROU_EXERCICE = "Exercice comptable : les dates sont figées par une écriture validée."

def test_le_verrou_d_exercice_ecrit_pour_le_bailleur_garde_son_texte(monkeypatch):
    """Documentation retirée de la version publique."""
    import sqlite3
    from services.comptes_exercices import RefusExercice
    from services.refus_metier import message_pour_utilisateur
    with pytest.raises(RefusExercice) as info:
        _modifier_avec_verrou(monkeypatch, sqlite3.IntegrityError(VERROU_EXERCICE))
    assert message_pour_utilisateur(info.value) == VERROU_EXERCICE

def test_une_autre_erreur_d_integrite_n_est_pas_un_refus_montre(monkeypatch):
    """Documentation retirée de la version publique."""
    import sqlite3
    from services.refus_metier import RefusMetier
    with pytest.raises(sqlite3.IntegrityError) as info:
        _modifier_avec_verrou(monkeypatch, sqlite3.IntegrityError(TEMOIN))
    assert not isinstance(info.value, RefusMetier)

def _corps(reponse):
    """Documentation retirée de la version publique."""
    return json.dumps(reponse.get_json(), ensure_ascii=False)

def _annonces(app):
    with app.session_transaction() as session:
        return [texte for _, texte in session.get('_flashes', [])]

def _societe_ir():
    return [{'id_societe': SOCIETE, 'regime_fiscal': 'IR', 'forme_juridique': 'SCI'}]

def _lever(exc):
    def _fonction(*args, **kwargs):
        raise exc
    return _fonction

def _preparer_exercice(monkeypatch, exc, voie):
    cible = 'services.comptes_exercices.valider_exercice_comptable' if voie != 'classique' \
        else 'routes.comptabilite.modifier_exercice_comptable'
    monkeypatch.setattr(cible, _lever(exc))

def _preparer_fiscal(monkeypatch, exc, voie, nom, attribut):
    monkeypatch.setattr('routes.fiscal.get_societes', _societe_ir)
    monkeypatch.setattr('routes.fiscal.annee_plancher', lambda: 2000)
    monkeypatch.setattr('routes.fiscal.entite_depose_2072', lambda *a: False)
    monkeypatch.setattr('routes.fiscal._photo_fonds_avant', lambda *a: None)
    monkeypatch.setattr('routes.fiscal.etat_depot_fonds', lambda *a, **k: {})
    monkeypatch.setattr('routes.fiscal.base_p229_n1', lambda *a: {'fonds': 0, 'brut': 0})
    monkeypatch.setattr('routes.fiscal._rendre_page_2072', lambda *a, **k: 'PAGE')
    monkeypatch.setattr(f'routes.fiscal.{attribut}', _lever(exc))

def _preparer_constat(monkeypatch, exc, voie):
    _preparer_fiscal(monkeypatch, exc, voie, 'constat', 'enregistrer_constat')

def _preparer_part_fonds(monkeypatch, exc, voie):
    _preparer_fiscal(monkeypatch, exc, voie, 'fonds', 'enregistrer_parts_fonds_travaux')

def _preparer_reponse_fonds(monkeypatch, exc, voie):
    _preparer_fiscal(monkeypatch, exc, voie, 'depose', 'enregistrer_reponse_fonds_229_deposee')

def _preparer_retrait(monkeypatch, exc, voie):
    _preparer_fiscal(monkeypatch, exc, voie, 'retrait', 'retirer_constat')

def _preparer_rapprochement(monkeypatch, exc, voie):
    import database
    original = database.fetchone

    def _lecture(sql, params=()):
        if 'FROM releve_bancaire' in sql:
            return {'id_ligne': 'L-FICTIVE', 'id_societe': SOCIETE, 'id_import': '', 'date_operation': '2026-01-15',
                    'montant': 100, 'id_transaction': ''}
        if 'FROM flux_financiers' in sql:
            return {'id_transaction': 'T-FICTIF', 'mois_facturation': '2026-01', 'rapproche': 0, 'id_societe': SOCIETE}
        return original(sql, params)

    monkeypatch.setattr(database, 'fetchone', _lecture)
    monkeypatch.setattr('db.loyers.rapprocher_ligne_bancaire_manuellement', _lever(exc))

CAS = {
    'exercice': ('/comptabilite/socle/SOC-FICTIF/exercice/EX-FICTIF/modifier',
                 {'date_debut': '2026-01-01', 'date_fin': '2026-12-31', 'statut': 'ouvert', 'regime_fiscal': 'IR'},
                 _preparer_exercice, 4),
    'constat': ('/fiscal/2072/SOC-FICTIF/constats-225',
                {'annee': '2026', 'motif': 'vacance', 'montant': '1'}, _preparer_constat, 0),
    'part_fonds': ('/fiscal/2072/SOC-FICTIF/fonds-travaux',
                   {'annee': '2026', 'id_depense': 'D-FICTIVE', 'part_D-FICTIVE': '1,00', 'montant_vu_D-FICTIVE': '100'},
                   _preparer_part_fonds, 1),
    'reponse_fonds': ('/fiscal/2072/SOC-FICTIF/fonds-travaux-depose',
                      {'annee': '2026', 'reponse': 'compris', 'depot_vu': 'x', 'fonds_vu': '0'},
                      _preparer_reponse_fonds, 2),
    'retrait': ('/fiscal/2072/SOC-FICTIF/constats-225/7/retirer', {}, _preparer_retrait, 0),
    'rapprochement': ('/rapprochement/L-FICTIVE/matcher', {'id_transaction': 'T-FICTIF'}, _preparer_rapprochement, 3),
}

def _refuser(app_test, monkeypatch, cle, voie, exc):
    url, donnees, preparer, _ = CAS[cle]
    preparer(monkeypatch, exc, voie)
    if voie == 'nav':
        return app_test.post(url, data=dict(donnees, nav_formulaire='formulaire-7a'), headers=ENTETES_NAV)
    if voie == 'carte':
        return app_test.post(url, data=dict(donnees, carte_interne='1'))
    return app_test.post(url, data=donnees)

@pytest.mark.parametrize('voie', ['nav', 'carte', 'classique'])
@pytest.mark.parametrize('cle', sorted(CAS))
def test_le_refus_ecrit_pour_le_bailleur_garde_son_texte_mot_pour_mot(app_test, monkeypatch, cle, voie):
    """Documentation retirée de la version publique."""
    classe = _classes()[CAS[cle][3]]
    texte = f"Refus fictif {cle} : corrigez la saisie puis recommencez."
    reponse = _refuser(app_test, monkeypatch, cle, voie, classe(texte))
    if voie == 'nav':
        assert reponse.status_code == 422 and reponse.get_json()['messages'] == [texte]
    elif voie == 'carte':
        assert reponse.status_code == 422 and texte in _corps(reponse)
    else:
        assert _annonces(app_test) == [texte]

@pytest.mark.parametrize('voie', ['nav', 'carte', 'classique'])
def test_exercice_erreur_interne_donne_le_message_generique_et_le_detail_au_journal(app_test, monkeypatch, caplog, voie):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    reponse = _refuser(app_test, monkeypatch, 'exercice', voie, ValueError(TEMOIN))
    if voie == 'nav':
        assert reponse.get_json()['messages'] == [MESSAGE_ERREUR_INTERNE]
    elif voie == 'carte':
        assert MESSAGE_ERREUR_INTERNE in _corps(reponse) and TEMOIN not in _corps(reponse)
    else:
        assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('cle', ['constat', 'part_fonds', 'reponse_fonds', 'retrait', 'rapprochement'])
def test_les_autres_sites_gardent_le_message_d_une_erreur_interne_pour_les_refus_metier_seulement(
        app_test, monkeypatch, caplog, cle):
    """Documentation retirée de la version publique."""
    reponse = _refuser(app_test, monkeypatch, cle, 'nav', ValueError(TEMOIN))
    assert TEMOIN not in reponse.get_data(as_text=True) and TEMOIN not in _corps(reponse)
    assert reponse.status_code == 500 and reponse.get_json()['etat'] == 'a_verifier'
    assert TEMOIN in caplog.text

def _sauvegarder_et_repondre(app_test, monkeypatch, tmp_path, voie, validation, ajout):
    import routes.locataires as locataires
    monkeypatch.setattr(locataires, 'get_locataire', lambda identifiant: {'id_bien_affecte': 'BIEN-FICTIF'})
    monkeypatch.setattr(locataires, 'valider_document_bail_unique_locataire', validation)
    monkeypatch.setattr(locataires, 'ajouter_document_enrichi', ajout)
    monkeypatch.setattr(locataires, 'UPLOAD_DIR', str(tmp_path))
    monkeypatch.setattr(locataires, 'render_template', lambda nom, **contexte: contexte['message'])
    donnees = {'doc_bail': (io.BytesIO(b'contenu fictif'), 'bail.pdf')}
    entetes = {}
    if voie == 'nav':
        entetes = ENTETES_NAV
    elif voie == 'carte':
        donnees['carte_interne'] = '1'
    with app_test.application.test_request_context('/locataires/LOC-FICTIF/modifier', method='POST', data=donnees,
                                                   headers=entetes):
        bilan = locataires._sauvegarder_documents_locataire('LOC-FICTIF')
        retour = locataires._reponse_documents_partiels('LOC-FICTIF', bilan)
        reponse = app_test.application.make_response(retour)
        assert reponse.status_code in (422, 500)
    return bilan, reponse

@pytest.mark.parametrize('voie', ['nav', 'carte', 'classique'])
def test_refus_de_bail_unique_garde_son_texte_par_les_trois_voies(app_test, monkeypatch, tmp_path, voie):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = "Un seul bail fictif par locataire : ce refus est écrit à la main."

    def _refus(*args, **kwargs):
        raise RefusMetier(texte)

    bilan, reponse = _sauvegarder_et_repondre(app_test, monkeypatch, tmp_path, voie, _refus, lambda **k: None)
    assert bilan['refuses'] == [{'nom': 'bail.pdf', 'motif': texte}]
    phrase = f"Pièce « bail.pdf » non enregistrée : {texte}"
    if voie == 'classique':
        assert phrase in reponse.get_data(as_text=True)
    else:
        assert phrase in _corps(reponse)

@pytest.mark.parametrize('voie', ['nav', 'carte', 'classique'])
def test_refus_de_bail_unique_value_error_ordinaire_donne_le_message_generique(app_test, monkeypatch, tmp_path, caplog, voie):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE

    def _interne(*args, **kwargs):
        raise ValueError(TEMOIN)

    bilan, reponse = _sauvegarder_et_repondre(app_test, monkeypatch, tmp_path, voie, _interne, lambda **k: None)
    assert bilan['refuses'] == [{'nom': 'bail.pdf', 'motif': MESSAGE_ERREUR_INTERNE}]
    montre = reponse.get_data(as_text=True) if voie == 'classique' else _corps(reponse)
    assert TEMOIN not in montre and MESSAGE_ERREUR_INTERNE in montre
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('voie', ['nav', 'carte', 'classique'])
def test_ajout_de_document_erreur_interne_donne_le_message_generique(app_test, monkeypatch, tmp_path, caplog, voie):
    """Documentation retirée de la version publique."""
    texte_technique = "Erreur technique pendant l'enregistrement ; vérifiez la présence de la pièce et ses liens."

    def _interne(**kwargs):
        raise ValueError(TEMOIN)

    bilan, reponse = _sauvegarder_et_repondre(app_test, monkeypatch, tmp_path, voie, lambda *a, **k: None, _interne)
    assert bilan['a_verifier'] == [{'nom': 'bail.pdf', 'motif': texte_technique}]
    montre = reponse.get_data(as_text=True) if voie == 'classique' else _corps(reponse)
    assert TEMOIN not in montre and texte_technique in montre
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('voie', ['nav', 'carte', 'classique'])
def test_ajout_de_document_refus_metier_garde_son_texte(app_test, monkeypatch, tmp_path, voie):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    texte = "Pièce déjà classée fictive : ce refus est écrit à la main."

    def _refus(**kwargs):
        raise RefusMetier(texte)

    bilan, reponse = _sauvegarder_et_repondre(app_test, monkeypatch, tmp_path, voie, lambda *a, **k: None, _refus)
    assert bilan['a_verifier'] == [{'nom': 'bail.pdf', 'motif': texte}]
    phrase = f"Pièce « bail.pdf » : résultat à vérifier. {texte}"
    montre = reponse.get_data(as_text=True) if voie == 'classique' else _corps(reponse)
    assert phrase in montre

@pytest.mark.parametrize('fichier,fonctions', [
    ('routes/comptabilite.py', {'socle_modifier_exercice'}),
    ('routes/fiscal.py', {'fiscal_2072_constat_valider', 'fiscal_2072_fonds_travaux', 'fiscal_2072_fonds_travaux_depose',
                          'fiscal_2072_constat_retirer'}),
    ('routes/rapprochement.py', {'rapprochement_matcher'}),
    ('routes/locataires.py', {'_sauvegarder_documents_locataire'}),
])
def test_aucun_texte_d_exception_dans_les_reponses_des_sites(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []
