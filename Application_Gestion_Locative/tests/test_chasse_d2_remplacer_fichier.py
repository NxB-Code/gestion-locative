"""Documentation retirée de la version publique."""
import hashlib
import io
from pathlib import Path

from tests.test_chasse_d1_ajout_rattachements import _ouvrir, _saisir, _sql, parc  # noqa: F401

ANCIEN, NEUF = b'%PDF-1.4 ancienne piece fictive', b'%PDF-1.4 nouvelle piece fictive'
REFUS = ("Ce document a été produit et remis par le logiciel : son fichier ne se remplace pas. Ajoutez l'autre fichier "
         "comme un nouveau document.")

def _md5(octets):
    return hashlib.md5(octets).hexdigest()

def _piece(db, tmp_path, ident):
    """Documentation retirée de la version publique."""
    fichier = Path(tmp_path) / 'uploads' / 'bien' / 'B1' / f'{ident}.pdf'
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_bytes(ANCIEN)
    _sql(db, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, statut, "
             "chemin_fichier, chemin_fichier_absolu, hash_md5) VALUES (?, 'bien', 'B1', 'Autre', 'Piece', 'Valide', ?, ?, ?)",
         (ident, f'bien/B1/{ident}.pdf', str(fichier), _md5(ANCIEN)))
    _sql(db, "INSERT INTO document_biens (id_document, id_bien) VALUES (?, 'B1')", (ident,))
    return fichier

def _modifier(client, ident, octets=None, **champs):
    donnees, action, _page = _ouvrir(client, f'/documents/{ident}/modifier')
    _saisir(donnees, **champs)
    if octets is not None:
        donnees['fichier'] = (io.BytesIO(octets), 'nouveau.pdf')
    return client.post(action, data=donnees)

def _colonnes(db, ident):
    return _sql(db, "SELECT chemin_fichier_absolu, hash_md5 FROM documents WHERE id_document = ?", (ident,))[0]

def test_le_fichier_remplace_est_celui_qu_on_ouvre(parc, db_test, tmp_path):
    ancien = _piece(db_test, tmp_path, 'DOC-REMPL')
    assert parc.get('/documents/DOC-REMPL/telecharger').data == ANCIEN
    assert _modifier(parc, 'DOC-REMPL', octets=NEUF).status_code == 302
    for adresse in ('telecharger', 'apercu', 'telecharger_niveau3'):
        assert parc.get(f'/documents/DOC-REMPL/{adresse}').data == NEUF, adresse
    absolu, empreinte = _colonnes(db_test, 'DOC-REMPL')
    assert Path(absolu) != ancien and Path(absolu).read_bytes() == NEUF and empreinte == _md5(NEUF)
    assert ancien.read_bytes() == ANCIEN

    donnees, action, _page = _ouvrir(parc, '/documents/ajouter')
    _saisir(donnees, type_document='Autre', nom_fichier='Retour')
    donnees['fichier'] = (io.BytesIO(ANCIEN), 'ancien.pdf')
    assert parc.post(action, data=donnees).status_code == 302

def test_un_document_sans_chemin_absolu_le_garde_vide(parc, db_test):
    """Documentation retirée de la version publique."""
    donnees, action, _page = _ouvrir(parc, '/documents/ajouter?type_entite=bien&id_entite=B1')
    _saisir(donnees, type_document='Autre', nom_fichier='Main')
    donnees['fichier'] = (io.BytesIO(ANCIEN), 'main.pdf')
    assert parc.post(action, data=donnees).status_code == 302
    ident = _sql(db_test, "SELECT id_document FROM documents")[0][0]
    assert _modifier(parc, ident, octets=NEUF).status_code == 302
    assert not _colonnes(db_test, ident)[0]
    assert parc.get(f'/documents/{ident}/telecharger').data == NEUF

def test_empreinte_deja_portee_par_un_autre_document_reste_vide(parc, db_test, tmp_path):
    _piece(db_test, tmp_path, 'DOC-REMPL')
    _sql(db_test, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, statut, hash_md5) "
                  "VALUES ('DOC-AUTRE', 'bien', 'B2', 'Autre', 'Deja', 'Valide', ?)", (_md5(NEUF),))
    assert _modifier(parc, 'DOC-REMPL', octets=NEUF).status_code == 302
    assert not _colonnes(db_test, 'DOC-REMPL')[1]
    assert parc.get('/documents/DOC-REMPL/telecharger').data == NEUF

def test_sans_fichier_joint_rien_ne_bouge(parc, db_test, tmp_path):
    ancien = _piece(db_test, tmp_path, 'DOC-NOTES')
    assert _modifier(parc, 'DOC-NOTES', notes='Relu').status_code == 302
    assert _colonnes(db_test, 'DOC-NOTES') == (str(ancien), _md5(ANCIEN))

def test_un_document_produit_par_le_logiciel_garde_son_fichier(parc, db_test, tmp_path):
    ancien = _piece(db_test, tmp_path, 'docgen-fictif')
    reponse = _modifier(parc, 'docgen-fictif', octets=NEUF, notes='Essai')
    from html import unescape
    assert REFUS in unescape(reponse.get_data(as_text=True))
    assert _colonnes(db_test, 'docgen-fictif') == (str(ancien), _md5(ANCIEN))
    assert _sql(db_test, "SELECT notes FROM documents WHERE id_document = 'docgen-fictif'")[0][0] in (None, '')
    assert parc.get('/documents/docgen-fictif/telecharger').data == ANCIEN

    assert _modifier(parc, 'docgen-fictif', notes='Classé').status_code == 302
    assert _sql(db_test, "SELECT notes FROM documents WHERE id_document = 'docgen-fictif'") == [('Classé',)]
