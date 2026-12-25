"""Documentation retirée de la version publique."""
import pytest

from db.documents import valider_document_bail_unique_locataire
from services.refus_metier import RefusMetier
from tests.test_chasse_d1_ajout_rattachements import _cocher, _ouvrir, _saisir, _sql, parc  # noqa: F401

def _bail_par_le_menu(client, nom):
    donnees, action, _page = _ouvrir(client, '/documents/ajouter')
    _saisir(donnees, type_document='Contrat de bail', nom_fichier=nom)
    return client.post(action, data=donnees)

def test_deux_baux_sans_locataire_sont_acceptes(parc, db_test):
    for nom in ('Premier', 'Second'):
        assert _bail_par_le_menu(parc, nom).status_code == 302
    assert _sql(db_test, "SELECT COUNT(*) FROM documents WHERE type_document = 'Contrat de bail'") == [(2,)]

def test_un_bail_sans_locataire_se_modifie(parc, db_test):
    for nom in ('Premier', 'Second'):
        assert _bail_par_le_menu(parc, nom).status_code == 302
    ident = _sql(db_test, "SELECT id_document FROM documents WHERE nom_fichier = 'Second'")[0][0]
    donnees, action, _page = _ouvrir(parc, f'/documents/{ident}/modifier')
    _saisir(donnees, notes='Relu')
    assert parc.post(action, data=donnees).status_code == 302
    assert _sql(db_test, "SELECT notes FROM documents WHERE id_document = ?", (ident,)) == [('Relu',)]

def test_la_regle_reste_entiere_pour_un_vrai_locataire(parc, db_test):
    for nom, attendu in (('Premier', 1), ('Second', 1)):
        donnees, action, page = _ouvrir(parc, '/documents/ajouter')
        _cocher(donnees, page, 'biens_lies', 'B1')
        _cocher(donnees, page, 'locataires_lies', 'L1')
        _saisir(donnees, type_document='Contrat de bail', nom_fichier=nom)
        parc.post(action, data=donnees)
        assert _sql(db_test, "SELECT COUNT(*) FROM documents") == [(attendu,)], nom

def test_la_garde_ne_juge_pas_general(db_test):
    _sql(db_test, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, statut) "
                  "VALUES ('DOC-G', 'locataire', 'general', 'Contrat de bail', 'g.pdf', 'Valide')")
    valider_document_bail_unique_locataire('DOC-AUTRE', 'general', type_document='Contrat de bail')
    _sql(db_test, "UPDATE documents SET id_entite = 'L1'")
    with pytest.raises(RefusMetier):
        valider_document_bail_unique_locataire('DOC-AUTRE', 'L1', type_document='Contrat de bail')
