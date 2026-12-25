"""Documentation retirée de la version publique."""
import pytest

from db import alertes, loyers

LIBELLE = 'Indexation du bail commercial à faire ou à vérifier — Preneur fictif C'

def _ligne(**plus):
    ligne = dict(id_locataire='PC', identite='Preneur fictif C', is_commercial=True, etat_commercial='a_appliquer',
                 commercial_triennale='', commercial_motif='', irl_sans_revision=False, revision_forclose=False,
                 revision_en_retard=False, revision_disponible=False, ref_manquante=False, ref_introuvable=False,
                 jours_avant_revision=None, id_bien_affecte=None)
    ligne.update(plus)
    return ligne

@pytest.mark.parametrize('plus,attendues', [
    ({'etat_commercial': 'a_jour'}, 0),
    ({'commercial_triennale': 'Révision triennale.'}, 0),
    ({'etat_commercial': 'a_appliquer'}, 1),
    ({'etat_commercial': 'refuse', 'commercial_motif': 'Indice non saisi.'}, 1),
    ({'etat_commercial': 'references_a_completer'}, 1),
], ids=['a_jour', 'triennale', 'a_appliquer', 'indice_manquant', 'references'])
def test_une_ligne_seulement_quand_il_y_a_a_faire(db_test, monkeypatch, plus, attendues):
    monkeypatch.setattr(loyers, 'get_revision_locataires', lambda id_societe=None: [_ligne(**plus)])
    assert len(loyers.get_alertes_irl()) == attendues
    messages = [a['message'] for a in alertes.get_toutes_alertes() if 'fictif C' in a['message']]
    assert messages == [LIBELLE] * attendues
