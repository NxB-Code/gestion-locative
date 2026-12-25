"""Documentation retirée de la version publique."""
from __future__ import annotations

import hashlib
import html
import io
import logging
import os
import sqlite3

import pytest

TYPE_QUITTANCE = 'Quittances de loyer'
TYPE_BAIL = 'Contrat de bail'

_PDF_FICTIF = b'%PDF-1.4\n%fake\n%%EOF\n'

ESPACE_FINE_INSECABLE = ' '
ESPACE_INSECABLE = ' '

@pytest.fixture
def db_f2a(db_test):
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_f2a', 'SCI Test F2A'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_f2a', 'soc_f2a', '3 rue Lot F2A', 42.0, 70000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_f2a', 'bien_f2a', 'Locataire Lot F2A', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return {'db_path': db_test, 'id_bien': 'bien_f2a', 'id_locataire': 'loc_f2a'}

@pytest.fixture
def client_f2a(db_f2a):
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-lot-f2a-majeurs'
    return app_module.app.test_client()

def _mock_extraction_pure(donnees, texte_natif='', verdict='correct'):
    """Documentation retirée de la version publique."""
    def _mock(chemin, type_sel, modele=None, timeout=20):
        return {
            'statut': 'ok', 'erreur': None,
            'type_document_selectionne': type_sel,
            'donnees': dict(donnees),
            'duree_ms': 1500,
            'score_confiance': None,
            'timeout_depasse': False,
            'verdict_local': verdict,
            'details_validation': {
                'champs_obligatoires_total': 3,
                'champs_obligatoires_presents': 3,
                'champs_mal_types': [],
                'champs_manquants': [],
            },
            'runtime_utilise': 'ollama',
            'modele_utilise': 'qwen3-vl:4b-instruct',
            'texte_natif': texte_natif,
        }
    return _mock

_DONNEES_QUITTANCE_PARFAITE = {
    'periode': '06/2025',
    'montant_eur': 900.0,
    'locataire_nom': 'Locataire Lot F2A',
    'bailleur_nom': 'SCI Test F2A',
    'adresse_bien': '3 rue Lot F2A',
}

def _poster_analyse(client, type_document, nom_fichier, bien='', locataire='',
                    contenu=_PDF_FICTIF):
    data = {
        'type_document_selectionne': type_document,
        'origine': 'global',
        'fichier': (io.BytesIO(contenu), nom_fichier),
    }
    if bien:
        data['bien'] = bien
    if locataire:
        data['locataire'] = locataire
    return client.post(
        '/documents/importer/analyser', data=data,
        content_type='multipart/form-data', follow_redirects=False,
    )

def _payload_session(client):
    with client.session_transaction() as sess:
        cle = next((k for k in sess.keys() if k.startswith('import_ia_')), None)
        assert cle is not None, "Payload de session d'import attendu"
        return sess[cle]

def _mock_bail_2025():
    """Documentation retirée de la version publique."""
    return _mock_extraction_pure({
        'date_debut': '2025-06-01',
        'loyer_hc_eur': 900.0,
        'locataire_nom': 'Locataire Lot F2A',
        'bailleur_nom': 'SCI Test F2A',
        'adresse_bien': '3 rue Lot F2A',
    })

def _poser_bail_bloquant(db_f2a):
    """Documentation retirée de la version publique."""
    from db.documents import ajouter_document_enrichi
    ajouter_document_enrichi(
        id_document='DOC-BAIL-F2A',
        type_entite='locataire',
        id_entite=db_f2a['id_locataire'],
        type_document=TYPE_BAIL,
        nom_fichier='bail_existant.pdf',
        date_emission='2024-01-01',
        chemin_fichier_absolu='',
        hash_md5='deadbeeff2a',
        niveau_exploitation='A',
        locataires_lies=[db_f2a['id_locataire']],
    )

def _lever_bail_bloquant(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "DELETE FROM document_locataires WHERE id_document = 'DOC-BAIL-F2A'"
        )
        conn.execute(
            "DELETE FROM document_biens WHERE id_document = 'DOC-BAIL-F2A'"
        )
        conn.execute("DELETE FROM documents WHERE id_document = 'DOC-BAIL-F2A'")
        conn.commit()
    finally:
        conn.close()

def test_h1a_auto_echec_apres_deplacement_reconfirmation_chemin_reel(
    client_f2a, db_f2a, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import

    _poser_bail_bloquant(db_f2a)
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_bail_2025(),
    )
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    r = _poster_analyse(
        client_f2a, TYPE_BAIL, 'bail_h1a.pdf',
        bien=db_f2a['id_bien'], locataire=db_f2a['id_locataire'],
    )
    assert r.status_code in (302, 303)
    location = r.headers.get('Location', '')
    assert '/documents/importer/preview/' in location, (
        f"Echec d'insertion -> repli preview attendu, vu {location}"
    )

    payload = _payload_session(client_f2a)
    chemin_session = payload.get('chemin_absolu') or ''
    assert os.path.isfile(chemin_session), (
        "La session doit porter le chemin REEL du fichier apres le "
        f"deplacement (R2-M4), vu {chemin_session!r} (absent du disque)"
    )
    assert os.sep + '2025' + os.sep in chemin_session, (
        "Le fichier doit avoir ete deplace sous le dossier 2025 (annee IA), "
        f"vu {chemin_session!r}"
    )

    _lever_bail_bloquant(db_f2a['db_path'])
    id_session = location.rsplit('/', 1)[-1]
    r2 = client_f2a.post(
        '/documents/importer/sauvegarder',
        data={
            'id_session': id_session,
            'type_document': TYPE_BAIL,
            'id_bien': db_f2a['id_bien'],
            'id_locataire': db_f2a['id_locataire'],
        },
        follow_redirects=False,
    )
    assert r2.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r2.headers.get('Location', '')

    conn = sqlite3.connect(db_f2a['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute(
            "SELECT id_document, chemin_fichier_absolu FROM documents"
        ).fetchall()
        assert len(docs) == 1
        chemin_en_base = docs[0]['chemin_fichier_absolu']
    finally:
        conn.close()
    assert chemin_en_base == chemin_session
    assert os.path.isfile(chemin_en_base), (
        "Le chemin enregistre en base doit pointer vers un fichier PRESENT "
        f"sur disque, vu {chemin_en_base!r}"
    )

def test_h1b_manuel_echec_apres_deplacement_reconfirmation_chemin_reel(
    client_f2a, db_f2a, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    _poser_bail_bloquant(db_f2a)
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_bail_2025(),
    )

    r = _poster_analyse(
        client_f2a, TYPE_BAIL, 'bail_h1b.pdf',
        bien=db_f2a['id_bien'], locataire=db_f2a['id_locataire'],
    )
    assert r.status_code in (302, 303)
    location = r.headers.get('Location', '')
    assert '/documents/importer/preview/' in location
    id_session = location.rsplit('/', 1)[-1]

    donnees_form = {
        'id_session': id_session,
        'type_document': TYPE_BAIL,
        'annee_document': '2025',
        'id_bien': db_f2a['id_bien'],
        'id_locataire': db_f2a['id_locataire'],
    }

    r2 = client_f2a.post(
        '/documents/importer/sauvegarder', data=donnees_form,
        follow_redirects=False,
    )
    assert r2.status_code in (302, 303)
    assert '/documents/importer/preview/' in r2.headers.get('Location', '')

    payload = _payload_session(client_f2a)
    chemin_session = payload.get('chemin_absolu') or ''
    assert os.path.isfile(chemin_session), (
        "Apres echec d'insertion post-deplacement, la session re-persistee "
        f"doit porter le chemin REEL, vu {chemin_session!r} (absent)"
    )
    assert os.sep + '2025' + os.sep in chemin_session

    assert payload.get('issue_a_verifier') is True
    _lever_bail_bloquant(db_f2a['db_path'])
    with sqlite3.connect(db_f2a['db_path']) as conn:
        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
    verrouille = client_f2a.post('/documents/importer/sauvegarder', data=donnees_form)
    assert verrouille.status_code == 302
    assert '/documents/importer/preview/' in verrouille.headers['Location']
    with sqlite3.connect(db_f2a['db_path']) as conn:
        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
    assert os.path.isfile(chemin_session)

    nouvelle_analyse = _poster_analyse(
        client_f2a, TYPE_BAIL, 'bail_h1b.pdf',
        bien=db_f2a['id_bien'], locataire=db_f2a['id_locataire'])
    assert nouvelle_analyse.status_code == 302
    nouvelle_session = nouvelle_analyse.headers['Location'].rsplit('/', 1)[-1]
    assert nouvelle_session != id_session
    with client_f2a.session_transaction() as sess:
        nouveau_payload = sess['import_ia_' + nouvelle_session]
        assert sess['import_ia_' + id_session]['chemin_absolu'] == chemin_session
        assert sess['import_ia_' + id_session]['issue_a_verifier'] is True
    r3 = client_f2a.post(
        '/documents/importer/sauvegarder',
        data={**donnees_form, 'id_session': nouvelle_session},
        follow_redirects=False,
    )
    assert r3.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r3.headers.get('Location', '')

    conn = sqlite3.connect(db_f2a['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute(
            "SELECT chemin_fichier_absolu FROM documents"
        ).fetchall()
        assert len(docs) == 1
        chemin_en_base = docs[0]['chemin_fichier_absolu']
    finally:
        conn.close()

    assert os.path.basename(chemin_en_base) == os.path.basename(nouveau_payload['chemin_absolu'])
    assert os.sep + '2025' + os.sep in chemin_en_base
    assert os.path.isfile(chemin_en_base)

def test_h2a_to_float_tolerant_espaces_unicode():
    from services.validations_metier import to_float_tolerant, _to_float

    for espace in (ESPACE_FINE_INSECABLE, ESPACE_INSECABLE, ' ', ' '):
        s = f"1{espace}234,56"
        assert to_float_tolerant(s) == pytest.approx(1234.56), (
            f"to_float_tolerant doit parser {s!r} (espace U+{ord(espace):04X})"
        )

    assert to_float_tolerant('900') == _to_float('900') == 900.0
    assert to_float_tolerant('bla') is None
    assert to_float_tolerant(None) is None

@pytest.mark.parametrize('espace', [ESPACE_FINE_INSECABLE, ESPACE_INSECABLE])
def test_h2b_chemin_validation_montant_espace_unicode(espace):
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    montant = f"1{espace}234,56"
    alertes = valider_donnees_extraction(
        {'montant_eur': montant},
        type_document=TYPE_QUITTANCE,
        texte_source='Decompte : solde crediteur en votre faveur.',
    )
    cibles = [a for a in alertes if a.get('champ_ia') == 'montant_eur'
              and a.get('severite') == 'bloquant']
    assert len(cibles) == 1, (
        f"Alerte crediteur attendue sur montant {montant!r}, vu {alertes}"
    )
    assert cibles[0]['valeur_suggeree'] == '-1234.56'

@pytest.mark.parametrize('espace,nom_fichier', [
    (ESPACE_FINE_INSECABLE, 'quittance_h2_202f.pdf'),
    (ESPACE_INSECABLE, 'quittance_h2_00a0.pdf'),
])
def test_h2c_conversion_centimes_auto_espace_unicode(
    client_f2a, db_f2a, monkeypatch, espace, nom_fichier,
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import

    donnees = {
        'date_debut': '2025-06-01',
        'loyer_hc_eur': f"1{espace}234,56",
        'locataire_nom': 'Locataire Lot F2A',
        'bailleur_nom': 'SCI Test F2A',
        'adresse_bien': '3 rue Lot F2A',
    }
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_extraction_pure(donnees),
    )
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    contenu = _PDF_FICTIF + nom_fichier.encode('ascii')
    r = _poster_analyse(
        client_f2a, TYPE_BAIL, nom_fichier,
        bien=db_f2a['id_bien'], locataire=db_f2a['id_locataire'],
        contenu=contenu,
    )
    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r.headers.get('Location', ''), (
        "L'import doit etre auto-accepte (montant plausible), "
        f"vu {r.headers.get('Location', '')}"
    )

    conn = sqlite3.connect(db_f2a['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        doc = conn.execute(
            "SELECT montant_cents FROM documents"
        ).fetchone()
    finally:
        conn.close()
    assert doc is not None
    assert doc['montant_cents'] == 123456, (
        "Le montant textuel avec separateur de milliers Unicode doit etre "
        f"converti en centimes exacts, vu {doc['montant_cents']!r}"
    )

def test_h3a_import_auto_ecart_info_et_warning_visibles_au_journal(
    client_f2a, db_f2a, monkeypatch,
):
    """Documentation retirée de la version publique."""

    import services.ia.gemma_import_client as gic
    import services.detection_ecarts as de
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure({
            'date_debut': '2025-06-01',
            'loyer_hc_eur': 900.0,
            'locataire_nom': 'Locataire Lot F2A',
            'bailleur_nom': 'SCI Test F2A',
            'adresse_bien': '3 rue Lot F2A',
        }),
    )

    def _ecart_info(*args, **kwargs):
        return [{
            'champ_ia': 'bailleur_nom', 'valeur_ia': 'SCI Test F2A',
            'champ_base': 'nom_societe', 'valeur_base': 'SCI TEST F2A',
            'severite': 'info',
            'message': 'Casse differente du nom de societe (info H3)',
            'categorie': 'ecart_base',
        }]

    def _warning_garde_fou(*args, **kwargs):
        return [{
            'champ': 'adresse_bien', 'code': 'annee_incoherente_nom_fichier',
            'message': 'Annee incoherente avec le nom de fichier (H3)',
        }]

    monkeypatch.setattr(de, 'comparer_ia_vs_base', _ecart_info)
    monkeypatch.setattr(gic, 'appliquer_gardes_fous', _warning_garde_fou)
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    r = _poster_analyse(
        client_f2a, TYPE_BAIL, 'bail_h3.pdf',
        bien=db_f2a['id_bien'], locataire=db_f2a['id_locataire'],
    )
    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r.headers.get('Location', ''), (
        "Un ecart 'info' sans suggestion et un warning sans severite ne "
        f"bloquent pas l'auto, vu {r.headers.get('Location', '')}"
    )

    from services.import_auto import lister_imports_auto
    lignes = lister_imports_auto()
    assert len(lignes) == 1
    alertes = lignes[0]['alertes_mineures']
    sources = sorted(a.get('source') for a in alertes)
    assert sources == ['ecart_info', 'warning_ia'], (
        f"Les deux categories doivent etre consignees, vu {alertes}"
    )
    messages = ' | '.join(a.get('message') or '' for a in alertes)
    assert 'Casse differente du nom de societe (info H3)' in messages
    assert 'Annee incoherente avec le nom de fichier (H3)' in messages

    body = html.unescape(
        client_f2a.get('/parametres/import_auto').get_data(as_text=True)
    )
    assert 'Casse differente du nom de societe (info H3)' in body
    assert 'Annee incoherente avec le nom de fichier (H3)' in body
    assert '>Info<' in body, "Etiquette de categorie 'Info' attendue"
    assert '>Garde-fou IA<' in body, "Etiquette 'Garde-fou IA' attendue"

def test_h3b_construire_alertes_journal_unites():
    """Documentation retirée de la version publique."""
    from services.import_auto import construire_alertes_journal

    ecarts = [
        {'champ_ia': 'periode', 'severite': 'mineur', 'message': 'M1',
         'categorie': 'validation_metier'},
        {'champ_ia': 'bailleur_nom', 'severite': 'info', 'message': 'M2',
         'categorie': 'ecart_base'},
        {'champ_ia': 'montant_eur', 'severite': 'majeur', 'message': 'M3',
         'categorie': 'validation_metier'},
    ]
    warnings = [

        {'champ': 'periode', 'message': 'M1', 'severite': 'mineur',
         'categorie': 'validation_metier'},

        {'champ': 'date_document', 'code': 'date_futur', 'message': 'M4'},

        {'champ': 'date_document', 'code': 'date_futur', 'message': 'M4'},

        {'champ': 'x', 'message': 'M5', 'severite': 'bloquant'},
    ]
    alertes = construire_alertes_journal(ecarts, warnings)
    assert [(a['source'], a['message']) for a in alertes] == [
        ('ecart_mineur', 'M1'),
        ('ecart_info', 'M2'),
        ('warning_ia', 'M4'),
    ]

    assert alertes[2]['champ_ia'] == 'date_document'

    assert construire_alertes_journal(None, None) == []
    assert construire_alertes_journal(['bidon'], [42]) == []

def _get_preview_body(client, reponse_analyse):
    location = reponse_analyse.headers.get('Location', '')
    assert '/documents/importer/preview/' in location
    r = client.get(location)
    assert r.status_code == 200
    return html.unescape(r.get_data(as_text=True))

def test_h4a_mode_auto_actif_decision_preparer_bandeau_et_motif(
    client_f2a, db_f2a, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(_DONNEES_QUITTANCE_PARFAITE, verdict='partiel'),
    )
    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    r = _poster_analyse(
        client_f2a, TYPE_QUITTANCE, 'quittance_h4a.pdf',
        bien=db_f2a['id_bien'],
    )
    body = _get_preview_body(client_f2a, r)
    assert 'bandeauMotifsAutoPreparer' in body
    assert 'Mode automatique actif pour ce type' in body
    assert "l'extraction n'est pas complète" in body, (
        "Le motif humain de verdict_non_correct doit etre affiche"
    )

    assert 'verdict_non_correct' not in body

def test_h4b_mode_non_actif_pas_de_bandeau(client_f2a, db_f2a, monkeypatch):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(_DONNEES_QUITTANCE_PARFAITE, verdict='partiel'),
    )
    r = _poster_analyse(
        client_f2a, TYPE_QUITTANCE, 'quittance_h4b.pdf',
        bien=db_f2a['id_bien'],
    )
    body = _get_preview_body(client_f2a, r)
    assert 'bandeauMotifsAutoPreparer' not in body
    assert 'Mode automatique actif pour ce type' not in body

def test_h4c_exception_du_decider_motif_erreur_decision_affiche(
    client_f2a, db_f2a, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    import services.import_auto as ia_mod
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(_DONNEES_QUITTANCE_PARFAITE),
    )
    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    def _decider_ko(*args, **kwargs):
        raise RuntimeError("panne simulee du decider (H4c)")

    monkeypatch.setattr(ia_mod, 'decider_auto_acceptation', _decider_ko)

    r = _poster_analyse(
        client_f2a, TYPE_QUITTANCE, 'quittance_h4c.pdf',
        bien=db_f2a['id_bien'],
    )
    body = _get_preview_body(client_f2a, r)
    assert 'bandeauMotifsAutoPreparer' in body
    assert 'la décision automatique a rencontré une erreur technique' in body

    conn = sqlite3.connect(db_f2a['db_path'])
    try:
        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
    finally:
        conn.close()

def test_h4d_libelles_motifs_auto_unites():
    """Documentation retirée de la version publique."""

    from services.import_auto import (
        libelles_motifs_auto, LIBELLES_MOTIFS_AUTO,
        MOTIF_CONTROLE_NON_PROUVE, MOTIF_SEVERITE_INCONNUE,
        MOTIF_TYPE_AUTRE_JAMAIS_AUTO, MOTIF_VERDICT_NON_CORRECT,
        MOTIF_ECART_BLOQUANT_OU_MAJEUR, MOTIF_WARNING_BLOQUANT,
        MOTIF_SUGGESTION_EN_ATTENTE, MOTIF_ERREUR_DECISION,
        MOTIF_MODE_NON_AUTO, MOTIF_SCORE_INSUFFISANT,
    )

    codes_requis = {
        MOTIF_CONTROLE_NON_PROUVE, MOTIF_SEVERITE_INCONNUE,
        MOTIF_TYPE_AUTRE_JAMAIS_AUTO, MOTIF_VERDICT_NON_CORRECT,
        MOTIF_ECART_BLOQUANT_OU_MAJEUR, MOTIF_WARNING_BLOQUANT,
        MOTIF_SUGGESTION_EN_ATTENTE, MOTIF_ERREUR_DECISION,
        MOTIF_SCORE_INSUFFISANT,
    }
    assert codes_requis == set(LIBELLES_MOTIFS_AUTO.keys())
    assert MOTIF_MODE_NON_AUTO not in LIBELLES_MOTIFS_AUTO

    libelles = libelles_motifs_auto(sorted(codes_requis))
    assert len(libelles) == len(codes_requis)
    for libelle in libelles:
        assert 'motif technique' not in libelle, (
            f"Aucun motif connu ne doit retomber sur le rendu technique : {libelle}"
        )

    assert libelles_motifs_auto(['code_bidon_futur']) == [
        'motif technique : code_bidon_futur'
    ]

    assert len(libelles_motifs_auto(
        [MOTIF_VERDICT_NON_CORRECT, MOTIF_VERDICT_NON_CORRECT, '', None]
    )) == 1
    assert libelles_motifs_auto(None) == []

def test_h5_warning_majeur_bloque_l_auto(db_test):

    from services.import_auto import (
        decider_auto_acceptation, definir_mode_import, MOTIF_WARNING_BLOQUANT,
        MOTIF_SCORE_INSUFFISANT,
    )
    definir_mode_import(TYPE_QUITTANCE, 'auto')

    def _resultat(severite_warning):
        return {
            'type_document_selectionne': TYPE_QUITTANCE,
            'verdict_local': 'correct',
            'ecarts_base': [],
            'warnings_ia': [{
                'champ': 'x', 'code': 'futur_garde_fou', 'message': 't',
                'severite': severite_warning,
            }],
            'controles_complets': True,
        }

    decision, motifs = decider_auto_acceptation(_resultat('majeur'))
    assert decision == 'preparer'
    assert motifs == [MOTIF_WARNING_BLOQUANT, MOTIF_SCORE_INSUFFISANT]

    decision, motifs = decider_auto_acceptation(_resultat('bloquant'))
    assert decision == 'preparer'
    assert motifs == [MOTIF_WARNING_BLOQUANT, MOTIF_SCORE_INSUFFISANT]

    for severite_ok in ('', 'mineur', 'info'):
        decision, motifs = decider_auto_acceptation(_resultat(severite_ok))
        assert decision == 'preparer', (
            f"severite {severite_ok!r} : preparer attendu (condition 7), motifs={motifs}"
        )
        assert motifs == [MOTIF_SCORE_INSUFFISANT]

def test_h6a_type_forge_slug_collision_ne_herite_pas_du_mode_auto(db_test):
    """Documentation retirée de la version publique."""
    from services.import_auto import (
        definir_mode_import, lire_mode_import, _slug_type_document,
        MODE_AUTO, MODE_PREPARER,
    )

    type_forge = 'Quittances de loyer!!!'

    assert _slug_type_document(type_forge) == _slug_type_document(TYPE_QUITTANCE)

    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True
    assert lire_mode_import(TYPE_QUITTANCE) == MODE_AUTO
    assert lire_mode_import(type_forge) == MODE_PREPARER, (
        "Un type forge qui slug-collisionne ne doit JAMAIS heriter du "
        "mode 'auto' du type legitime"
    )

    assert definir_mode_import(type_forge, 'auto') is False

def test_h6b_referentiel_indisponible_repli_preparer(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import services.import_auto as ia_mod
    from services.import_auto import definir_mode_import, MODE_PREPARER

    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    def _types_ko():
        raise RuntimeError("referentiel indisponible (H6b)")

    monkeypatch.setattr(ia_mod, '_types_connus', _types_ko)
    assert ia_mod.lire_mode_import(TYPE_QUITTANCE) == MODE_PREPARER

def test_h7_invariant_flag_bloquant_meme_si_exception_entre_les_deux(
    client_f2a, db_f2a, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    import services.validations_metier as vm

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(_DONNEES_QUITTANCE_PARFAITE),
    )

    alerte_bloquante = {
        'champ_ia': 'siren', 'valeur_ia': '123456789', 'champ_base': '',
        'valeur_base': '', 'severite': 'bloquant', 'message': 'SIREN invalide (H7)',
        'categorie': 'validation_metier', 'valeur_suggeree': '',
    }
    monkeypatch.setattr(
        vm, 'valider_donnees_extraction', lambda *a, **k: [alerte_bloquante],
    )

    def _comporte_ko(*args, **kwargs):
        raise RuntimeError("panne simulee entre flag et fusion (H7)")

    monkeypatch.setattr(vm, 'comporte_alerte_bloquante', _comporte_ko)

    r = _poster_analyse(client_f2a, TYPE_QUITTANCE, 'quittance_h7.pdf')
    assert r.status_code in (302, 303)
    payload = _payload_session(client_f2a)

    bloquants_en_session = [
        a for a in (payload.get('ecarts_base') or [])
        if (a.get('severite') or '') == 'bloquant'
    ]

    assert not (
        bloquants_en_session and not payload.get('comporte_ecart_bloquant')
    ), (
        "Alertes bloquantes presentes SANS flag comporte_ecart_bloquant : "
        "l'acquittement ne serait pas exige a la sauvegarde (R1-m5)"
    )

    conn = sqlite3.connect(db_f2a['db_path'])
    try:
        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
    finally:
        conn.close()

def test_h8_succes_auto_ecrit_le_cache_ia(client_f2a, db_f2a, monkeypatch):

    import services.ia.gemma_import_client as gic
    import services.cache_ia as cache_mod
    from services.import_auto import definir_mode_import

    donnees = {
        'date_debut': '2025-06-01',
        'loyer_hc_eur': 900.0,
        'locataire_nom': 'Locataire Lot F2A',
        'bailleur_nom': 'SCI Test F2A',
        'adresse_bien': '3 rue Lot F2A',
    }
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(donnees),
    )
    assert definir_mode_import(TYPE_BAIL, 'auto') is True

    appels = []

    def _ecrire_cache_espion(**kwargs):
        appels.append(kwargs)

    monkeypatch.setattr(cache_mod, 'ecrire_cache', _ecrire_cache_espion)

    r = _poster_analyse(
        client_f2a, TYPE_BAIL, 'bail_h8.pdf',
        bien=db_f2a['id_bien'], locataire=db_f2a['id_locataire'],
    )
    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r.headers.get('Location', ''), (
        f"Succes auto attendu, vu {r.headers.get('Location', '')}"
    )

    assert len(appels) == 1, (
        "Avant F2a, le `return` du bloc auto precedait l'ecriture cache : "
        f"AUCUN import auto n'etait jamais mis en cache. Vu {len(appels)} appel(s)."
    )
    appel = appels[0]
    assert appel['hash_md5'] == hashlib.md5(_PDF_FICTIF).hexdigest()
    assert appel['type_document'] == TYPE_BAIL
    assert appel['modele'] == 'qwen3-vl:4b-instruct'
    assert (appel['donnees'] or {}).get('montant_euros') == 900.0

def test_h9_json_corrompu_drapeau_et_badge_entree_illisible(
    client_f2a, db_f2a,
):
    from services.import_auto import enregistrer_import_auto, lister_imports_auto

    enregistrer_import_auto(
        type_document='Devis', nom_fichier='devis_sain.pdf',
        donnees={'montant_euros': 10.0}, alertes_mineures=[],
        id_document_cree='DOC-H9-SAIN',
    )

    conn = sqlite3.connect(db_f2a['db_path'])
    try:
        conn.execute(
            """INSERT INTO journal_imports_auto (
                    horodatage, type_document, nom_fichier, donnees_json,
                    alertes_mineures_json, id_document_cree, revu
               ) VALUES ('2026-07-07 10:00:00', 'Devis', 'corrompu.pdf',
                         '{pas du json', '[]', 'DOC-H9-KO1', 0)""",
        )
        conn.execute(
            """INSERT INTO journal_imports_auto (
                    horodatage, type_document, nom_fichier, donnees_json,
                    alertes_mineures_json, id_document_cree, revu
               ) VALUES ('2026-07-07 10:01:00', 'Devis', 'mauvais_type.pdf',
                         '[1, 2, 3]', '"pas une liste"', 'DOC-H9-KO2', 0)""",
        )
        conn.commit()
    finally:
        conn.close()

    lignes = {l['nom_fichier']: l for l in lister_imports_auto()}
    assert lignes['devis_sain.pdf']['entree_illisible'] is False
    assert lignes['corrompu.pdf']['entree_illisible'] is True, (
        "JSON indecodable -> drapeau entree_illisible"
    )
    assert lignes['mauvais_type.pdf']['entree_illisible'] is True, (
        "JSON valide mais de mauvais type -> drapeau entree_illisible"
    )

    assert lignes['corrompu.pdf']['donnees'] == {}
    assert lignes['mauvais_type.pdf']['alertes_mineures'] == []

    body = html.unescape(
        client_f2a.get('/parametres/import_auto').get_data(as_text=True)
    )
    assert body.count('Entrée illisible') == 2, (
        "Le badge « Entrée illisible » doit marquer les 2 lignes corrompues"
    )
    assert 'badge-entree-illisible' in body

def test_h10_echec_comptage_badge_warning_avec_trace(
    db_test, monkeypatch, caplog,
):
    import services.import_auto as ia_mod
    from routes.documents import _nb_imports_auto_non_revus

    def _comptage_ko(*args, **kwargs):
        raise RuntimeError("panne simulee du comptage (H10)")

    monkeypatch.setattr(ia_mod, 'compter_imports_auto', _comptage_ko)

    with caplog.at_level(logging.WARNING):
        resultat = _nb_imports_auto_non_revus()

    assert resultat == 0, "Le repli defensif 0 doit rester (page jamais cassee)"
    enregistrements = [
        rec for rec in caplog.records
        if rec.levelno == logging.WARNING and 'non revus' in rec.getMessage()
    ]
    assert enregistrements, (
        "Un log WARNING (plus un simple INFO) est attendu quand le badge "
        f"retombe a 0, vu {[r.levelname for r in caplog.records]}"
    )
    assert enregistrements[0].exc_info, "exc_info attendu sur le WARNING"

def test_h11a_helper_libelle_affichage_type_document():
    from services.import_auto import libelle_affichage_type_document

    assert libelle_affichage_type_document('Budget previsionnel') == (
        'Budget prévisionnel'
    )
    assert libelle_affichage_type_document('Decompte annuel de charges') == (
        'Décompte annuel de charges'
    )
    assert libelle_affichage_type_document('Reglement de copropriete') == (
        'Règlement de copropriété'
    )

    assert libelle_affichage_type_document(TYPE_QUITTANCE) == TYPE_QUITTANCE
    assert libelle_affichage_type_document(None) == ''
    assert libelle_affichage_type_document('') == ''

def test_h11b_ecran_reglage_et_journal_affichent_les_libelles_accentues(
    client_f2a, db_f2a,
):
    from services.import_auto import enregistrer_import_auto

    enregistrer_import_auto(
        type_document='Budget previsionnel', nom_fichier='budget_h11.pdf',
        donnees={}, alertes_mineures=[], id_document_cree='DOC-H11',
    )

    body = html.unescape(
        client_f2a.get('/parametres/import_auto').get_data(as_text=True)
    )

    assert 'Budget prévisionnel' in body
    assert 'Décompte annuel de charges' in body
    assert 'Règlement de copropriété' in body

    assert 'value="Budget previsionnel"' in body
    assert 'value="Decompte annuel de charges"' in body
    assert 'value="Reglement de copropriete"' in body
