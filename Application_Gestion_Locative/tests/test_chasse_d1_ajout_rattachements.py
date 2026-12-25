"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup

from db.documents import get_documents_par_bien, get_documents_par_locataire

FORMULAIRE = 'form[data-form-document]'

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        resultat = conn.execute(requete, params).fetchall()
        conn.commit()
        return resultat
    finally:
        conn.close()

@pytest.fixture
def parc(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import helpers
    from routes import documents
    dossier = tmp_path / 'uploads'
    dossier.mkdir()
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(dossier))
    monkeypatch.setattr(documents, 'UPLOAD_DIR', str(dossier))
    _sql(db_test, "INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Fictive Un')")
    for bien, societe in (('B1', 'S1'), ('B2', 'S1'), ('B9', None)):
        _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2) VALUES (?, ?, ?, 40)",
             (bien, societe, f'{bien} rue Fictive'))
    for loc, bien in (('L1', 'B1'), ('L2', 'B2')):
        _sql(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire) "
                      "VALUES (?, ?, ?, 'Actif')", (loc, bien, f'Locataire {loc}'))
    return app_test

def _champs(html):
    """Documentation retirée de la version publique."""
    page = BeautifulSoup(html, 'html.parser')
    formulaire = page.select_one(FORMULAIRE)
    donnees = {}
    for el in formulaire.select('input, select, textarea'):
        nom = el.get('name')
        if not nom or el.has_attr('disabled'):
            continue
        if el.name == 'select':
            option = el.select_one('option[selected]') or el.select_one('option')
            valeur = option.get('value', option.get_text().strip()) if option else ''
        elif el.name == 'textarea':
            valeur = el.get_text()
        else:
            genre = (el.get('type') or 'text').lower()
            if genre in ('file', 'submit', 'button') or (genre in ('checkbox', 'radio') and not el.has_attr('checked')):
                continue
            valeur = el.get('value', '')
        donnees.setdefault(nom, []).append(valeur)
    return donnees, formulaire['action'], page

def _ouvrir(client, url):
    reponse = client.get(url)
    assert reponse.status_code == 200
    return _champs(reponse.get_data(as_text=True))

def _cases_cochees(page, nom):
    return sorted(c['value'] for c in page.select(f'{FORMULAIRE} input[name={nom}][checked]'))

def _cocher(donnees, page, nom, *valeurs):
    """Documentation retirée de la version publique."""
    presentes = {c['value'] for c in page.select(f'{FORMULAIRE} input[type=checkbox][name={nom}]')}
    assert set(valeurs) <= presentes, (nom, valeurs, presentes)
    donnees[nom] = sorted(set(donnees.get(nom, [])) | set(valeurs))

def _saisir(donnees, **champs):
    for nom, valeur in champs.items():
        donnees[nom] = [valeur]

def _un_document(db):
    lignes = _sql(db, "SELECT id_document, type_entite, id_entite FROM documents")
    assert len(lignes) == 1, lignes
    return lignes[0]

def _liens(db, ident):
    return (sorted(r[0] for r in _sql(db, "SELECT id_bien FROM document_biens WHERE id_document = ?", (ident,))),
            sorted(r[0] for r in _sql(db, "SELECT id_locataire FROM document_locataires WHERE id_document = ?", (ident,))))

def _rien_d_ecrit(db):
    for table in ('documents', 'document_biens', 'document_locataires'):
        assert _sql(db, f"SELECT COUNT(*) FROM {table}") == [(0,)], table

def test_sans_contexte_bien_et_locataire_coches_le_document_est_sur_les_deux_fiches(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter')
    _cocher(donnees, page, 'biens_lies', 'B1')
    _cocher(donnees, page, 'locataires_lies', 'L1')
    _saisir(donnees, type_document='Autre', nom_fichier='Releve fictif')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('bien', 'B1')
    assert _liens(db_test, ident) == (['B1'], ['L1'])
    for lecture in (get_documents_par_bien('B1'), get_documents_par_locataire('L1')):
        assert [d['id_document'] for d in lecture] == [ident]
    for fiche in ('/portefeuille/biens/B1?rubrique=documents', '/portefeuille/locataires/L1?rubrique=documents'):
        assert 'Releve fictif' in parc.get(fiche).get_data(as_text=True), fiche

def test_ouvert_depuis_le_bien_1_puis_le_bien_2_coche_les_deux_l_ont(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter?type_entite=bien&id_entite=B1')
    assert _cases_cochees(page, 'biens_lies') == ['B1']
    assert page.select_one('#societeSimple option[selected]')['value'] == 'S1'
    _saisir(donnees, type_document='Autre', nom_fichier='Plan fictif')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('bien', 'B1') and _liens(db_test, ident) == (['B1'], [])

    donnees, action, page = _ouvrir(parc, f'/documents/{ident}/modifier')
    _cocher(donnees, page, 'biens_lies', 'B2')
    assert parc.post(action, data=donnees).status_code == 302
    assert _liens(db_test, ident)[0] == ['B1', 'B2']
    assert [d['id_document'] for d in get_documents_par_bien('B1')] == [ident]

def test_depuis_le_bien_1_decoche_au_profit_du_bien_2(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter?type_entite=bien&id_entite=B1')
    _cocher(donnees, page, 'biens_lies', 'B2')
    donnees['biens_lies'] = ['B2']
    donnees['societes_selection'] = []
    _saisir(donnees, type_document='Autre', nom_fichier='Plan fictif')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('bien', 'B2') and _liens(db_test, ident) == (['B2'], [])

def test_ouvert_depuis_un_locataire_sa_case_est_cochee_et_le_lien_ecrit(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter?type_entite=locataire&id_entite=L1')
    assert _cases_cochees(page, 'locataires_lies') == ['L1'] and _cases_cochees(page, 'biens_lies') == []
    _saisir(donnees, type_document='Autre', nom_fichier='Piece fictive')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('locataire', 'L1') and _liens(db_test, ident) == ([], ['L1'])

def test_un_envoi_sans_case_depuis_un_bien_ecrit_quand_meme_sa_liaison(parc, db_test):
    """Documentation retirée de la version publique."""
    reponse = parc.post('/documents/ajouter?type_entite=bien&id_entite=B1',
                        data={'type_document': 'Autre', 'nom_fichier': 'Sans case', 'statut': 'Valide'})
    assert reponse.status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('bien', 'B1') and _liens(db_test, ident) == (['B1'], [])

def test_sans_aucune_case_le_rattachement_ne_change_pas(parc, db_test):
    donnees, action, _page = _ouvrir(parc, '/documents/ajouter')
    _saisir(donnees, type_document='Autre', nom_fichier='Libre')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('locataire', 'general') and _liens(db_test, ident) == ([], [])

def test_locataire_d_un_autre_bien_refus_rien_d_ecrit_cases_gardees(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter')
    _cocher(donnees, page, 'biens_lies', 'B1')
    _cocher(donnees, page, 'locataires_lies', 'L2')
    _saisir(donnees, type_document='Autre', nom_fichier='Refuse')
    reponse = parc.post(action, data=donnees)
    assert reponse.status_code in (200, 400, 422)
    texte = reponse.get_data(as_text=True)
    assert "n'appartient" in texte or 'n&#39;appartient' in texte
    _rien_d_ecrit(db_test)
    _d, _a, rendue = _champs(texte)
    assert _cases_cochees(rendue, 'biens_lies') == ['B1'] and _cases_cochees(rendue, 'locataires_lies') == ['L2']

@pytest.mark.parametrize('biens', [['B-ABSENT'], ['B1', 'B-ABSENT']], ids=['seul', 'avec_un_vrai_bien'])
def test_bien_inconnu_refus_rien_d_ecrit(parc, db_test, biens):
    reponse = parc.post('/documents/ajouter', data={'type_document': 'Autre', 'nom_fichier': 'X', 'statut': 'Valide',
                                                    'biens_lies': biens})
    assert reponse.status_code in (200, 400, 422)
    assert 'Bien introuvable : décochez-le' in reponse.get_data(as_text=True)
    _rien_d_ecrit(db_test)

def test_bien_sans_societe_coche_refus_mais_sa_propre_fiche_n_est_pas_bloquee(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter')
    _cocher(donnees, page, 'biens_lies', 'B9')
    _saisir(donnees, type_document='Autre', nom_fichier='X')
    reponse = parc.post(action, data=donnees)
    assert 'Cochez au moins une soci' in reponse.get_data(as_text=True)
    _rien_d_ecrit(db_test)

    donnees, action, page = _ouvrir(parc, '/documents/ajouter?type_entite=bien&id_entite=B9')
    assert _cases_cochees(page, 'biens_lies') == ['B9']
    _saisir(donnees, type_document='Autre', nom_fichier='Y')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('bien', 'B9') and _liens(db_test, ident) == (['B9'], [])

def test_refus_puis_case_autre_piece_le_document_garde_ses_liaisons(parc, db_test):
    premier = {'type_document': 'Facture travaux', 'nom_fichier': 'F1', 'statut': 'Valide', 'numero_piece': 'FA-77',
               'montant_euros': '100,00'}
    assert parc.post('/documents/ajouter', data=premier).status_code == 302
    donnees, action, page = _ouvrir(parc, '/documents/ajouter')
    _cocher(donnees, page, 'biens_lies', 'B1')
    _cocher(donnees, page, 'locataires_lies', 'L1')
    _saisir(donnees, type_document='Facture travaux', nom_fichier='F2', numero_piece='FA-77', montant_euros='250,00')
    reponse = parc.post(action, data=donnees)
    donnees, action, rendue = _champs(reponse.get_data(as_text=True))
    _cocher(donnees, rendue, 'autre_piece_ok', '1')
    assert parc.post(action, data=donnees).status_code == 302
    ident = _sql(db_test, "SELECT id_document FROM documents WHERE nom_fichier = 'F2'")[0][0]
    assert _liens(db_test, ident) == (['B1'], ['L1'])

def test_attestation_d_assurance_reportee_pour_chaque_locataire_coche(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter')
    _cocher(donnees, page, 'biens_lies', 'B1', 'B2')
    _cocher(donnees, page, 'locataires_lies', 'L1', 'L2')
    attestation = 'Attestation assurance MRH'
    assert page.select_one(f'{FORMULAIRE} select[name=type_document] option[value="{attestation}"]')
    _saisir(donnees, type_document=attestation, nom_fichier='Attestation', date_emission='2026-11-01')
    assert parc.post(action, data=donnees).status_code == 302
    assert _sql(db_test, "SELECT id_locataire, date_attestation_assurance FROM locataires ORDER BY id_locataire") == [
        ('L1', '2026-11-01'), ('L2', '2026-11-01')]

def test_bail_unique_pour_chaque_locataire_coche(parc, db_test):
    _sql(db_test, "INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, statut) "
                  "VALUES ('DOC-BAIL', 'locataire', 'L2', 'Contrat de bail', 'bail.pdf', 'Valide')")
    donnees, action, page = _ouvrir(parc, '/documents/ajouter')
    _cocher(donnees, page, 'biens_lies', 'B1', 'B2')
    _cocher(donnees, page, 'locataires_lies', 'L1', 'L2')
    _saisir(donnees, type_document='Contrat de bail', nom_fichier='Second')
    reponse = parc.post(action, data=donnees)
    assert 'bail valide existe deja' in reponse.get_data(as_text=True)
    assert _sql(db_test, "SELECT COUNT(*) FROM documents") == [(1,)]
    assert _sql(db_test, "SELECT COUNT(*) FROM document_locataires") == [(0,)]

def test_depuis_un_locataire_decoche_au_profit_d_un_autre(parc, db_test):
    """Documentation retirée de la version publique."""
    donnees, action, page = _ouvrir(parc, '/documents/ajouter?type_entite=locataire&id_entite=L1')
    donnees['locataires_lies'] = []
    _cocher(donnees, page, 'locataires_lies', 'L2')
    _saisir(donnees, type_document='Attestation assurance MRH', nom_fichier='Attestation', date_emission='2026-11-01')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('locataire', 'L2') and _liens(db_test, ident) == ([], ['L2'])
    dates = dict(_sql(db_test, "SELECT id_locataire, date_attestation_assurance FROM locataires"))
    assert not dates['L1'] and dates['L2'] == '2026-11-01'

def test_depuis_un_bien_decoche_au_profit_d_un_locataire(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter?type_entite=bien&id_entite=B1')
    donnees['biens_lies'] = []
    _cocher(donnees, page, 'locataires_lies', 'L2')
    _saisir(donnees, type_document='Autre', nom_fichier='Piece fictive')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('locataire', 'L2') and _liens(db_test, ident) == ([], ['L2'])

def test_depuis_un_locataire_encore_coche_avec_son_bien_le_rattachement_reste(parc, db_test):
    donnees, action, page = _ouvrir(parc, '/documents/ajouter?type_entite=locataire&id_entite=L1')
    _cocher(donnees, page, 'biens_lies', 'B1')
    _saisir(donnees, type_document='Autre', nom_fichier='Piece fictive')
    assert parc.post(action, data=donnees).status_code == 302
    ident, type_entite, id_entite = _un_document(db_test)
    assert (type_entite, id_entite) == ('locataire', 'L1') and _liens(db_test, ident) == (['B1'], ['L1'])
