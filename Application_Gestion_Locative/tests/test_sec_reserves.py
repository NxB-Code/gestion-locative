"""Documentation retirée de la version publique."""
import os

import pytest

IDENTIFIANTS_REFUSES = ['CON .txt', 'COM1 .log', 'LPT2 .x', 'COM0', 'LPT0', 'COM²', 'LPT²']
TEMOINS_ACCEPTES = ['Facture fictive', 'CONTRAT fictif', 'CO N', 'NU L.txt']
CAUSE_NOM_RESERVE = "est un nom réservé par Windows"

class _FichierFictif:
    def __init__(self, nom, contenu=b'contenu fictif'):
        self.filename = nom
        self._contenu = contenu

    def save(self, destination):
        destination.write(self._contenu)

class _FichiersFictifs:
    def __init__(self, *fichiers):
        self._fichiers = list(fichiers)

    def getlist(self, nom):
        return list(self._fichiers) if nom == 'justificatifs' else []

@pytest.fixture
def flux_isole(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.flux as flux_mod
    racine = tmp_path / 'sandbox' / 'flux'
    racine.mkdir(parents=True)
    monkeypatch.setattr(flux_mod, 'UPLOAD_DIR_FLUX', os.path.realpath(str(racine)))
    appels = []
    monkeypatch.setattr(flux_mod, 'ajouter_document_flux', lambda **kw: appels.append(kw))
    return flux_mod, racine, tmp_path / 'sandbox', appels

def _sauvegarder(flux_mod, id_transaction, nom_fichier='justificatif_fictif.txt'):
    import app as flask_app_module
    from flask import get_flashed_messages
    with flask_app_module.app.test_request_context('/'):
        flux_mod._sauvegarder_justificatifs_flux(id_transaction, _FichiersFictifs(_FichierFictif(nom_fichier)))
        return get_flashed_messages(with_categories=True)

def _tout_ce_qui_existe(dossier):
    return sorted(os.path.relpath(os.path.join(r, n), dossier)
                  for r, ds, fs in os.walk(dossier) for n in ds + fs)

@pytest.mark.parametrize('identifiant', IDENTIFIANTS_REFUSES)
def test_refus_helpers_leve_valueerror(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    flux_mod, racine, bac, appels = flux_isole
    with pytest.raises(ValueError):
        chemin_document_confine(identifiant, racine=str(racine))

@pytest.mark.parametrize('identifiant', IDENTIFIANTS_REFUSES)
def test_refus_cause_exacte_ecrite_a_la_main(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    assert flux_mod._cause_refus_confinement(identifiant) == CAUSE_NOM_RESERVE

@pytest.mark.parametrize('identifiant', IDENTIFIANTS_REFUSES)
def test_refus_par_les_justificatifs_dit_nom_reserve(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    avant = _tout_ce_qui_existe(bac)
    texte = ' '.join(m for _, m in _sauvegarder(flux_mod, identifiant))
    assert texte.startswith("Les justificatifs n'ont pas été enregistrés :")
    assert 'nom réservé' in texte
    assert 'séparateur' not in texte
    assert _tout_ce_qui_existe(bac) == avant
    assert appels == []

@pytest.mark.parametrize('identifiant', TEMOINS_ACCEPTES)
def test_temoins_acceptes_ecrivent_sous_la_racine(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    flux_mod, racine, bac, appels = flux_isole
    chemin_document_confine(identifiant, racine=str(racine))
    assert _sauvegarder(flux_mod, identifiant) == []
    fichiers = os.listdir(racine / identifiant)
    assert len(fichiers) == 1 and fichiers[0].endswith('_justificatif_fictif.txt')
    assert len(appels) == 1 and appels[0]['id_transaction'] == identifiant

@pytest.mark.parametrize('segment', IDENTIFIANTS_REFUSES + ['con', 'Nul.txt', 'CONIN$'])
def test_fonction_commune_vrai_pour_les_noms_reserves(segment):
    """Documentation retirée de la version publique."""
    from helpers import est_nom_reserve_windows
    assert est_nom_reserve_windows(segment) is True

@pytest.mark.parametrize('segment', TEMOINS_ACCEPTES + ['COM10'])
def test_fonction_commune_faux_pour_les_noms_ordinaires(segment):
    """Documentation retirée de la version publique."""
    from helpers import est_nom_reserve_windows
    assert est_nom_reserve_windows(segment) is False

def test_espace_en_tete_n_est_pas_retiree(flux_isole):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine, est_nom_reserve_windows
    flux_mod, racine, bac, appels = flux_isole
    assert est_nom_reserve_windows(' CON') is False
    chemin_document_confine(' CON', racine=str(racine))
    assert _sauvegarder(flux_mod, ' CON') == []
    fichiers = os.listdir(racine / ' CON')
    assert len(fichiers) == 1 and fichiers[0].endswith('_justificatif_fictif.txt')
    assert len(appels) == 1 and appels[0]['id_transaction'] == ' CON'
