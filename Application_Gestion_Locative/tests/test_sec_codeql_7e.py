"""Documentation retirée de la version publique."""
import contextlib
import html as html_lib
import re
from pathlib import Path

import pytest

from tests.test_bic_a_recettes_dues import _bien, _flux, _locataire, _societe, _sql
from tests.test_doc1_s2b_bilan_sortie import LOC, sortie  # noqa: F401  (fixture du locataire fictif sorti)
from tests.test_sec_codeql_6a import _appels_str_de_l_exception
from tests.test_sec_codeql_7a import _corps, _sauvegarder_et_repondre

APP = Path(__file__).resolve().parent.parent
TEMOIN = "détail interne témoin C:/chemin/fictif"
TEXTE_TECHNIQUE = "Erreur technique pendant l'enregistrement ; vérifiez la présence de la pièce et ses liens."
SOUMISSION_DEJA_VUE = ("Cette soumission a déjà été enregistrée avec un autre contenu. "
                       "Ouvrez un nouveau formulaire pour une correction.")

DONNEES_SORTIE = {
    "date_sortie": "2026-03-31", "dg_montant": "800.00", "dg_loyers": "100", "dg_degradations": "150",
    "dg_nettoyage": "50", "dg_autres": "25", "statut_dg": "Restitué", "remise_cles": "2026-03-31",
    "date_restitution": "2026-04-20", "notes_edl": "RAS", "motif_sortie": "Fin de bail",
    "exception_edl_sortie": "on", "exception_edl_note": "EDL papier signé fictif.",
    "jeton_restitution": "jeton-sec-7e",
}

def _page(reponse):
    """Documentation retirée de la version publique."""
    return re.sub(r"\s+", " ", html_lib.unescape(reponse.get_data(as_text=True)))

def test_site_a_la_soumission_deja_vue_garde_son_texte_a_l_ecran(sortie, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr("db.loyers.calculer_charges_reelles", lambda *_a, **_k: {"ecart": 0})
    premiere = app_test.post(f"/locataires/{LOC}/sortie", data=DONNEES_SORTIE)
    assert premiere.status_code in (302, 303), premiere.status_code
    autre = dict(DONNEES_SORTIE, dg_loyers="90", dg_autres="35")
    seconde = app_test.post(f"/locataires/{LOC}/sortie", data=autre)
    assert SOUMISSION_DEJA_VUE in _page(seconde)

@pytest.mark.parametrize('cible', ['routes.locataires.enregistrer_restitution_unique',
                                   'services.journal_sortie.reserver_sortie'])
def test_site_a_une_erreur_interne_donne_le_message_generique_et_le_detail_au_journal(
        sortie, app_test, monkeypatch, caplog, cible):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE

    def _interne(*args, **kwargs):
        raise ValueError(TEMOIN)

    monkeypatch.setattr(cible, _interne)
    reponse = app_test.post(f"/locataires/{LOC}/sortie", data=DONNEES_SORTIE)
    page = _page(reponse)
    assert MESSAGE_ERREUR_INTERNE in page
    assert TEMOIN not in page
    assert TEMOIN in caplog.text

class _Resultat:
    def __init__(self, ligne):
        self._ligne = ligne

    def fetchone(self):
        return self._ligne

def _semer_rapprochement(db):
    _societe(db, 'SOC-FICTIVE', 'LMNP', 0)
    _bien(db, 'BIEN-FICTIF', 'SOC-FICTIVE')
    _locataire(db, 'LOC-FICTIF', 'BIEN-FICTIF')
    _flux(db, 'LOC-FICTIF', '2026-01', loyer=60000, charges=0)
    _sql(db, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens, statut, "
             "id_transaction, id_transaction_matched) VALUES ('L-FICTIVE', 'SOC-FICTIVE', '2026-01-15', 'VIR FICTIF', "
             "10000, 'credit', 'Non rapproché', '', '')")

ID_FLUX_FICTIF = 'FLX-LOC-FICTIF-2026-01'

CAS_PAIEMENT = {

    'flux_introuvable': "Cette ligne de paiement est introuvable : rechargez la page.",
    'flux_rapproche': "Impossible d'ajouter un détail de paiement sur une ligne de paiement déjà rapprochée.",
    'date_future': "La date d'encaissement (15/01/2099) ne peut pas être dans le futur.",
    'montant_trop_grand': "Le montant saisi dépasse le solde restant de la ligne de paiement. Reste autorisé : 50,00 €.",
}

@pytest.mark.parametrize('cle', sorted(CAS_PAIEMENT))
def test_site_b_chaque_refus_de_paiement_garde_son_texte_dans_le_refus_du_rapprochement(app_test, db_test, monkeypatch, cle):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    from services.refus_metier import message_pour_utilisateur
    texte = CAS_PAIEMENT[cle]
    _semer_rapprochement(db_test)

    def _refuser(*args, **kwargs):
        raise loyers.RefusPaiement(texte)

    monkeypatch.setattr(loyers, 'ajouter_paiement_detail', _refuser)
    with pytest.raises(loyers.RefusRapprochementManuel) as refus:
        loyers.rapprocher_ligne_bancaire_manuellement('L-FICTIVE', ID_FLUX_FICTIF)
    assert message_pour_utilisateur(refus.value) == texte

def refus_de_la_vraie_fonction(db_test):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    from services.refus_metier import message_pour_utilisateur
    _semer_rapprochement(db_test)
    textes = {}

    def _lever(cle, *arguments):
        with pytest.raises(loyers.RefusPaiement) as refus:
            loyers.ajouter_paiement_detail(*arguments)
        textes[cle] = message_pour_utilisateur(refus.value).replace('\u00a0', ' ')

    _lever('flux_introuvable', 'FLX-ABSENT', '2026-01-15', 10000)
    _lever('date_future', ID_FLUX_FICTIF, '2099-01-15', 10000)
    loyers.ajouter_paiement_detail(ID_FLUX_FICTIF, '2026-01-10', 55000)
    _lever('montant_trop_grand', ID_FLUX_FICTIF, '2026-01-15', 10000)
    _sql(db_test, "UPDATE flux_financiers SET rapproche = 1 WHERE id_transaction = ?", (ID_FLUX_FICTIF,))
    _lever('flux_rapproche', ID_FLUX_FICTIF, '2026-01-15', 1000)
    return textes

def test_site_b_les_quatre_refus_de_paiement_sont_leves_par_la_vraie_fonction(app_test, db_test):
    """Documentation retirée de la version publique."""
    assert refus_de_la_vraie_fonction(db_test) == CAS_PAIEMENT

def test_site_b_une_erreur_interne_donne_le_message_generique_et_le_detail_au_journal(app_test, db_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    from services.refus_metier import MESSAGE_ERREUR_INTERNE, message_pour_utilisateur

    def _interne(*args, **kwargs):
        raise ValueError(TEMOIN)

    _semer_rapprochement(db_test)
    monkeypatch.setattr(loyers, 'ajouter_paiement_detail', _interne)
    with pytest.raises(loyers.RefusRapprochementManuel) as refus:
        loyers.rapprocher_ligne_bancaire_manuellement('L-FICTIVE', ID_FLUX_FICTIF)
    assert message_pour_utilisateur(refus.value) == MESSAGE_ERREUR_INTERNE
    assert TEMOIN not in refus.value.message_utilisateur
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('pre_controle_reel', [True, False], ids=['chemin_complet', 'garde_du_paiement_seule'])
def test_r3_le_refus_du_point_de_reprise_garde_son_texte_dans_le_refus_du_rapprochement(app_test, db_test, monkeypatch,
                                                                                       pre_controle_reel):
    """Documentation retirée de la version publique."""
    import db.rapprochement_loyers as rapprochement_loyers
    from db.loyers import RefusRapprochementManuel, rapprocher_ligne_bancaire_manuellement
    from db.point_de_reprise import message_paiement
    from services.refus_metier import message_pour_utilisateur
    _semer_rapprochement(db_test)
    _sql(db_test, "UPDATE locataires SET mois_reprise = '2026-03' WHERE id_locataire = 'LOC-FICTIF'")
    if not pre_controle_reel:
        _flux(db_test, 'LOC-FICTIF', '2026-03', loyer=60000, charges=0)
        _sql(db_test, "UPDATE releve_bancaire SET date_operation = '2026-03-15' WHERE id_ligne = 'L-FICTIVE'")
        monkeypatch.setattr(rapprochement_loyers, 'refus_paiement_flux', lambda *a, **k: None)
    with pytest.raises(RefusRapprochementManuel) as refus:
        rapprocher_ligne_bancaire_manuellement('L-FICTIVE', ID_FLUX_FICTIF)
    assert message_pour_utilisateur(refus.value) == message_paiement('2026-03')

@pytest.mark.parametrize('nom', ['RefusPaiementAvantReprise', 'RefusReprise'])
def test_r3_les_refus_du_point_de_reprise_sont_des_refus_metier_et_des_value_error(nom):
    """Documentation retirée de la version publique."""
    import db.point_de_reprise as point_de_reprise
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    classe = getattr(point_de_reprise, nom)
    assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)
    texte = point_de_reprise.message_paiement('2026-03') if nom == 'RefusPaiementAvantReprise' else \
        point_de_reprise.message_reprise_regime('IS')
    try:
        raise classe(texte)
    except ValueError as exc:
        assert message_pour_utilisateur(exc) == str(exc) == texte

@pytest.mark.parametrize('nom', ['RefusPaiement', 'RefusSoumissionPaiement'])
def test_les_refus_de_paiement_sont_des_refus_metier_et_des_value_error(nom):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    classe = getattr(loyers, nom)
    assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)
    texte = "Refus fictif de paiement : corrigez la saisie puis recommencez."
    for attrapee in (ValueError, classe, RefusMetier):
        try:
            raise classe(texte)
        except attrapee as exc:
            assert exc.message_utilisateur == str(exc) == message_pour_utilisateur(exc) == texte

def test_r1_la_majoration_incalculable_est_un_refus_metier_qui_garde_son_texte():
    """Documentation retirée de la version publique."""
    from db.depot_garantie import MajorationDGIncalculable
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    assert issubclass(MajorationDGIncalculable, RefusMetier) and issubclass(MajorationDGIncalculable, ValueError)
    texte = "Loyer en principal introuvable pour LOC-FICTIF : renseignez le loyer HC du bail sur la fiche du locataire."
    try:
        raise MajorationDGIncalculable(texte)
    except ValueError as exc:
        assert message_pour_utilisateur(exc) == str(exc) == texte

def test_le_refus_de_soumission_de_paiement_est_leve_avec_son_texte(monkeypatch):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    from services.refus_metier import message_pour_utilisateur

    class _Connexion:
        def execute(self, sql, params=()):
            if 'soumissions_paiement' in sql:
                return _Resultat({'contenu': 'autre contenu', 'statut': 'Soldé', 'trop_percu_cents': 0})
            return _Resultat(None)

    monkeypatch.setattr(loyers, 'get_db_context', lambda *a, **k: contextlib.nullcontext(_Connexion()))
    with pytest.raises(loyers.RefusSoumissionPaiement) as refus:
        loyers.ajouter_paiement_detail('T-FICTIF', '2026-01-15', 100, soumission='jeton-fictif')
    assert message_pour_utilisateur(refus.value) == (
        'Cette demande est déjà enregistrée avec d’autres données. Rechargez la page pour un nouveau paiement.')

def _identifiant(parcours, id_locataire, jeton):
    import hashlib
    return 'DG-' + hashlib.sha256((parcours + ':' + id_locataire + ':' + jeton).encode('utf8')).hexdigest()

def test_le_refus_d_une_soumission_de_sortie_est_un_refus_metier():
    """Documentation retirée de la version publique."""
    import sqlite3
    from db.operations import enregistrer_restitution_unique
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("CREATE TABLE restitutions_dg (id_restitution TEXT, id_locataire TEXT, montant_dg INTEGER)")
        conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, montant_dg) VALUES (?, ?, ?)",
                     (_identifiant('sortie', LOC, 'jeton-fictif'), LOC, 1))
        with pytest.raises(ValueError) as refus:
            enregistrer_restitution_unique(conn, {'id_locataire': LOC, 'montant_dg': 80000}, 'jeton-fictif', 'sortie')
        assert isinstance(refus.value, RefusMetier)
        assert message_pour_utilisateur(refus.value) == SOUMISSION_DEJA_VUE
    finally:
        conn.close()

@pytest.mark.parametrize('voie', ['nav', 'carte', 'classique'])
def test_ajout_de_document_value_error_ordinaire_donne_le_texte_technique_avec_sa_consigne(
        app_test, monkeypatch, tmp_path, caplog, voie):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE

    def _interne(**kwargs):
        raise ValueError(TEMOIN)

    bilan, reponse = _sauvegarder_et_repondre(app_test, monkeypatch, tmp_path, voie, lambda *a, **k: None, _interne)
    assert bilan['a_verifier'] == [{'nom': 'bail.pdf', 'motif': TEXTE_TECHNIQUE}]
    montre = reponse.get_data(as_text=True) if voie == 'classique' else _corps(reponse)
    assert TEXTE_TECHNIQUE in montre
    assert TEMOIN not in montre and MESSAGE_ERREUR_INTERNE not in montre
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('fichier,fonctions', [
    ('routes/locataires.py', {'locataire_sortie'}),
    ('db/loyers.py', {'rapprocher_ligne_bancaire_manuellement'}),
    ('db/operations.py', {'calculer_solde_tout_compte'}),
])
def test_aucun_texte_d_exception_dans_les_deux_sites(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []
