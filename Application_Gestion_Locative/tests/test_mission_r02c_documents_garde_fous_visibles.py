"""Documentation retirée de la version publique."""
import pytest

from routes.documents import _session_import_payload

def test_payload_garde_fous_erreur_technique_par_defaut_false():
    """Documentation retirée de la version publique."""
    payload = _session_import_payload(
        id_session='sess1', id_document='doc1', chemin_absolu='/tmp/x.pdf',
        nom_fichier_original='x.pdf', hash_md5='abc', extension='pdf',
        taille_octets=100, donnees_ia={}, statut_ia='ok', erreur_ia=None,
        id_bien_prefer='', id_locataire_prefer='',
    )
    assert payload['garde_fous_erreur_technique'] is False

def test_payload_garde_fous_erreur_technique_propage_true():
    """Documentation retirée de la version publique."""
    payload = _session_import_payload(
        id_session='sess2', id_document='doc2', chemin_absolu='/tmp/y.pdf',
        nom_fichier_original='y.pdf', hash_md5='def', extension='pdf',
        taille_octets=200, donnees_ia={}, statut_ia='ok', erreur_ia=None,
        id_bien_prefer='', id_locataire_prefer='',
        warnings_ia=[],
        garde_fous_erreur_technique=True,
    )
    assert payload['garde_fous_erreur_technique'] is True
    assert payload['warnings_ia'] == []
