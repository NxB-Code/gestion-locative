"""Documentation retirée de la version publique."""
from __future__ import annotations

import ast
import io
import os
import sqlite3

import pytest

TYPE_QUITTANCE = 'Quittances de loyer'
TYPE_FOURNISSEUR = 'Contrat fournisseur'
TYPE_DECOMPTE = 'Décompte de charges définitif'

_PDF_FICTIF = b'%PDF-1.4\n%fake\n%%EOF\n'

@pytest.fixture
def db_d3(db_test):
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_d3', 'SCI Test Fixes D3'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_d3', 'soc_d3', '3 rue Fixes D3', 42.0, 70000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_d3', 'bien_d3', 'Locataire Fixes D3', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return {'db_path': db_test, 'id_bien': 'bien_d3', 'id_locataire': 'loc_d3'}

@pytest.fixture
def client_d3(db_d3):
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-lot-fixes-d3'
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
    'locataire_nom': 'Locataire Fixes D3',
    'bailleur_nom': 'SCI Test Fixes D3',
    'adresse_bien': '3 rue Fixes D3',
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

def _payload_pour_session(client, id_session):
    with client.session_transaction() as sess:
        return sess.get('import_ia_' + id_session)

def _id_session_depuis(reponse):
    location = reponse.headers.get('Location', '')
    assert '/documents/importer/preview/' in location, (
        f"Redirection preview attendue, vu {location!r}"
    )
    return location.rsplit('/', 1)[-1]

def _flashes(client):
    with client.session_transaction() as sess:
        return [str(m) for _cat, m in (sess.get('_flashes') or [])]

def _compter_documents(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        conn.close()

@pytest.mark.parametrize('valeur', [
    '2026/13/32',
    '2026.13.32',
    '2026-13-32T00:00:00',
    '2026-13-32 00:00',
    '32/13/2026 14:30',
])
def test_d1a_dates_evasives_calendairement_impossibles_bloquantes(valeur):
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    alertes = valider_donnees_extraction({'date_debut': valeur})
    cibles = [a for a in alertes if a['champ_ia'] == 'date_debut']
    assert len(cibles) == 1, (
        f"Alerte attendue pour {valeur!r} (contournement F-01), vu {alertes}"
    )
    assert cibles[0]['severite'] == 'bloquant', (
        f"Syntaxe de date reconnue + calendrier impossible = BLOQUANT, "
        f"vu {cibles[0]}"
    )

def test_d1b_syntaxe_inconnue_alerte_majeure_format_non_reconnu():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    for valeur in ('20261332', '1er juillet 2024'):
        alertes = valider_donnees_extraction({'date_debut': valeur})
        cibles = [a for a in alertes if a['champ_ia'] == 'date_debut']
        assert len(cibles) == 1, f"Alerte attendue pour {valeur!r}, vu {alertes}"
        assert cibles[0]['severite'] == 'majeur'
        assert 'format de date non reconnu' in cibles[0]['message'].lower()

def test_d1c_auto_refusee_type_a_date_optionnelle_date_evasive(
    client_d3, db_d3, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure({
            'fournisseur_nom': 'Fournisseur Test D3',
            'date_debut': '2026/13/32',
        }),
    )
    assert definir_mode_import(TYPE_FOURNISSEUR, 'auto') is True

    r = _poster_analyse(
        client_d3, TYPE_FOURNISSEUR, 'contrat_d1c.pdf',
        bien=db_d3['id_bien'],
    )
    assert r.status_code in (302, 303)
    id_session = _id_session_depuis(r)

    payload = _payload_pour_session(client_d3, id_session)
    assert payload is not None
    bloquantes = [
        a for a in (payload.get('ecarts_base') or [])
        if a.get('champ_ia') == 'date_debut'
        and (a.get('severite') or '') == 'bloquant'
    ]
    assert bloquantes, (
        "L'alerte calendaire bloquante sur date_debut doit etre presentee "
        f"en preview, vu {payload.get('ecarts_base')}"
    )
    assert payload.get('comporte_ecart_bloquant') is True
    assert _compter_documents(db_d3['db_path']) == 0, (
        "La date invalide ne doit JAMAIS entrer en base en mode auto"
    )

def test_d2a_solde_coproprietaire_et_autres_retenues_couverts():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    alertes = valider_donnees_extraction(
        {'solde_coproprietaire_eur': 85.2},
        texte_source='Solde crediteur de 85,20 EUR en votre faveur.',
    )
    cibles = [a for a in alertes
              if a['champ_ia'] == 'solde_coproprietaire_eur'
              and a['severite'] == 'bloquant']
    assert len(cibles) == 1, f"Alerte crediteur attendue, vu {alertes}"
    assert cibles[0]['valeur_suggeree'] == '-85.2'

    alertes = valider_donnees_extraction({'solde_coproprietaire_eur': -9999999})
    assert any(
        a['champ_ia'] == 'solde_coproprietaire_eur'
        and a['severite'] == 'bloquant' for a in alertes
    ), f"Negatif hors contexte -> bloquant attendu, vu {alertes}"

    alertes = valider_donnees_extraction({'autres_retenues_eur': 123456789.0})
    assert any(
        a['champ_ia'] == 'autres_retenues_eur'
        and a['severite'] == 'majeur' for a in alertes
    ), f"Seuil d'aberration attendu, vu {alertes}"

def test_d2b_inventaire_ast_schemas_verrou_anti_reintroduction():
    """Documentation retirée de la version publique."""
    from services.validations_metier import (
        est_champ_montant, CHAMPS_FLOAT_NON_MONETAIRES,
    )

    chemin = os.path.join(
        os.path.dirname(__file__), '..', 'services', 'ia',
        'gemma_import_client.py',
    )
    with open(chemin, encoding='utf-8') as fp:
        arbre = ast.parse(fp.read())

    schemas = None
    for noeud in ast.walk(arbre):
        cible = getattr(noeud, 'target', None) or (
            (getattr(noeud, 'targets', None) or [None])[0]
        )
        if getattr(cible, 'id', '') == 'SCHEMAS_EXTRACTION_PURE':
            schemas = ast.literal_eval(noeud.value)
            break
    assert isinstance(schemas, dict) and schemas, (
        "SCHEMAS_EXTRACTION_PURE introuvable (ou non litteral) dans l'AST "
        "de gemma_import_client.py — maintenir le verrou F-02"
    )

    champs_float = sorted({
        (type_doc, champ.get('nom') or '')
        for type_doc, schema in schemas.items()
        for champ in (schema.get('champs') or [])
        if champ.get('type_python') == 'float'
    })
    assert champs_float, "Inventaire float vide : le verrou ne prouve rien"

    non_couverts = [
        (type_doc, nom) for type_doc, nom in champs_float
        if not est_champ_montant(nom) and nom not in CHAMPS_FLOAT_NON_MONETAIRES
    ]
    assert non_couverts == [], (
        "Champs float des schemas HORS regles montant ET HORS exclusion "
        f"explicite : {non_couverts}. Ajoutez-les aux regles (suffixe _eur/"
        "_euros ou motifs) ou, si ce ne sont PAS des montants, a "
        "CHAMPS_FLOAT_NON_MONETAIRES (services/validations_metier.py)."
    )

    assert est_champ_montant('solde_coproprietaire_eur') is True
    assert est_champ_montant('autres_retenues_eur') is True
    assert est_champ_montant('tantiemes') is False
    assert est_champ_montant('surface_m2') is False

def test_d3a_confirmation_manuelle_valeurs_invalides_reboucle_sans_ecriture(
    client_d3, db_d3, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(_DONNEES_QUITTANCE_PARFAITE),
    )

    r = _poster_analyse(
        client_d3, TYPE_QUITTANCE, 'quittance_d3a.pdf',
        bien=db_d3['id_bien'], locataire=db_d3['id_locataire'],
    )
    id_session = _id_session_depuis(r)
    payload_avant = _payload_pour_session(client_d3, id_session)
    assert payload_avant.get('comporte_ecart_bloquant') is False, (
        "Prerequis du scenario : analyse PROPRE (aucun ecart bloquant)"
    )

    r2 = client_d3.post(
        '/documents/importer/sauvegarder',
        data={
            'id_session': id_session,
            'type_document': TYPE_QUITTANCE,
            'date_document': '2026-13-32',

            'montant_euros': '',
            'annee_document': '2024',
            'id_bien': db_d3['id_bien'],
            'id_locataire': db_d3['id_locataire'],
        },
        follow_redirects=False,
    )
    _assert_preview_reponse(r2, id_session)

    assert _compter_documents(db_d3['db_path']) == 0, (
        "RIEN ne doit etre ecrit en base au re-bouclage"
    )
    messages = r2.get_data(as_text=True)
    assert 'Sauvegarde refusée' in messages

    payload = _payload_pour_session(client_d3, id_session)
    assert payload.get('comporte_ecart_bloquant') is True
    assert any(
        a.get('champ_ia') == 'date_document'
        and (a.get('severite') or '') == 'bloquant'
        for a in (payload.get('ecarts_base') or [])
    ), f"Alerte sur date_document attendue au payload, vu {payload.get('ecarts_base')}"

def test_d3b_acquittement_explicite_puis_warning_montant_illisible(
    client_d3, db_d3, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(_DONNEES_QUITTANCE_PARFAITE),
    )

    r = _poster_analyse(
        client_d3, TYPE_QUITTANCE, 'quittance_d3b.pdf',
        bien=db_d3['id_bien'], locataire=db_d3['id_locataire'],
    )
    id_session = _id_session_depuis(r)

    donnees_form = {
        'id_session': id_session,
        'type_document': TYPE_QUITTANCE,
        'date_document': '2026-13-32',

        'montant_euros': '450,00',
        'annee_document': '2024',
        'id_bien': db_d3['id_bien'],
        'id_locataire': db_d3['id_locataire'],
    }

    r2 = client_d3.post(
        '/documents/importer/sauvegarder', data=donnees_form,
        follow_redirects=False,
    )
    _assert_preview_reponse(r2, id_session)
    assert _compter_documents(db_d3['db_path']) == 0

    r3 = client_d3.post(
        '/documents/importer/sauvegarder',
        data={**donnees_form, 'confirme_ecarts_bloquants': '1'},
        follow_redirects=False,
    )
    assert r3.status_code in (302, 303)
    assert '/documents/importer/preview/' not in r3.headers.get('Location', ''), (
        "L'acquittement explicite doit permettre d'enregistrer (pas de "
        f"boucle infinie), vu {r3.headers.get('Location', '')}"
    )
    messages = ' | '.join(_flashes(client_d3))
    assert 'Montant illisible' not in messages, (
        f"Un montant lisible ne doit déclencher aucun refus de montant, vu {messages!r}"
    )

    conn = sqlite3.connect(db_d3['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute(
            "SELECT date_emission, montant_cents FROM documents"
        ).fetchall()
    finally:
        conn.close()
    assert len(docs) == 1
    assert docs[0]['montant_cents'] == 45000

def test_d4_double_preview_meme_hash_un_seul_document(
    client_d3, db_d3, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(_DONNEES_QUITTANCE_PARFAITE),
    )

    r_a = _poster_analyse(
        client_d3, TYPE_QUITTANCE, 'quittance_d4_a.pdf',
        bien=db_d3['id_bien'], locataire=db_d3['id_locataire'],
    )
    id_session_a = _id_session_depuis(r_a)
    r_b = _poster_analyse(
        client_d3, TYPE_QUITTANCE, 'quittance_d4_b.pdf',
        bien=db_d3['id_bien'], locataire=db_d3['id_locataire'],
    )
    id_session_b = _id_session_depuis(r_b)
    assert id_session_a != id_session_b

    def _sauvegarder(id_session):
        return client_d3.post(
            '/documents/importer/sauvegarder',
            data={
                'id_session': id_session,
                'type_document': TYPE_QUITTANCE,
                'id_bien': db_d3['id_bien'],
                'id_locataire': db_d3['id_locataire'],
            },
            follow_redirects=False,
        )

    r1 = _sauvegarder(id_session_a)
    assert '/documents/importer/preview/' not in r1.headers.get('Location', ''), (
        "La premiere confirmation doit aboutir"
    )
    r2 = _sauvegarder(id_session_b)
    assert f'/documents/importer/preview/{id_session_b}' in (
        r2.headers.get('Location', '')
    ), "La seconde confirmation du meme hash doit re-boucler proprement"
    messages = ' | '.join(_flashes(client_d3))
    assert 'deja en base' in messages, (
        f"Message doublon existant attendu, vu {messages!r}"
    )

    conn = sqlite3.connect(db_d3['db_path'])
    try:
        nb = conn.execute(
            "SELECT COUNT(*) FROM documents GROUP BY hash_md5"
        ).fetchall()
    finally:
        conn.close()
    assert nb == [(1,)], (
        f"1 seul document par hash_md5 attendu, vu {nb}"
    )

@pytest.mark.parametrize('donnees', [
    {'date_debut': ['2026-13-32']},
    {'montant_eur': ['-500']},
    {'montant_eur': {'v': -500}},
])
def test_d5_valeur_liste_ou_dict_alerte_majeure(donnees):
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    champ = next(iter(donnees))
    alertes = valider_donnees_extraction(donnees)
    cibles = [a for a in alertes if a['champ_ia'] == champ]
    assert len(cibles) == 1, f"Alerte attendue pour {donnees}, vu {alertes}"
    assert cibles[0]['severite'] == 'majeur'
    assert 'type de valeur inattendu' in cibles[0]['message'].lower()

    assert valider_donnees_extraction({'locataire_nom': ['a', 'b']}) == []

def test_d6_motclef_crediteur_au_milieu_de_14000_chars_detecte(
    client_d3, db_d3, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    texte = (
        'x' * 7000
        + ' Solde crediteur de 85,20 EUR en votre faveur. '
        + 'x' * 7000
    )
    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(
            {'annee_document': 2024, 'montant_eur': 85.2,
             'syndic_nom': 'Cabinet Test'},
            texte_natif=texte,
        ),
    )

    r = _poster_analyse(client_d3, TYPE_DECOMPTE, 'decompte_d6.pdf')
    id_session = _id_session_depuis(r)
    payload = _payload_pour_session(client_d3, id_session)
    cibles = [
        a for a in (payload.get('ecarts_base') or [])
        if a.get('champ_ia') == 'montant_eur'
        and (a.get('severite') or '') == 'bloquant'
        and a.get('categorie') == 'validation_metier'
    ]
    assert cibles, (
        "Le mot-clef crediteur au MILIEU du texte doit desormais etre vu "
        f"(texte integral), vu ecarts_base={payload.get('ecarts_base')}"
    )
    assert payload.get('comporte_ecart_bloquant') is True

def test_d7_rejeu_cache_warnings_validation_metier_non_dupliques(
    client_d3, db_d3, monkeypatch,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    import services.cache_ia as cache_mod

    appels_ia = []
    mock_nominal = _mock_extraction_pure({
        **_DONNEES_QUITTANCE_PARFAITE,
        'periode': 'juin 2025',
    })

    def _mock_compteur(chemin, type_sel, modele=None, timeout=20):
        appels_ia.append(1)
        return mock_nominal(chemin, type_sel, modele=modele, timeout=timeout)

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure', _mock_compteur,
    )
    monkeypatch.setattr(
        cache_mod, 'obtenir_modele_actif_pour_cache',
        lambda: 'qwen3-vl:4b-instruct',
    )

    r1 = _poster_analyse(
        client_d3, TYPE_QUITTANCE, 'quittance_d7.pdf',
        bien=db_d3['id_bien'], locataire=db_d3['id_locataire'],
    )
    id_session_1 = _id_session_depuis(r1)
    payload_1 = _payload_pour_session(client_d3, id_session_1)
    warnings_vm_1 = [
        w for w in (payload_1.get('warnings_ia') or [])
        if w.get('categorie') == 'validation_metier'
    ]
    assert len(warnings_vm_1) == 1, (
        f"1 warning validation_metier attendu au 1er import, vu {warnings_vm_1}"
    )

    r2 = _poster_analyse(
        client_d3, TYPE_QUITTANCE, 'quittance_d7_rejeu.pdf',
        bien=db_d3['id_bien'], locataire=db_d3['id_locataire'],
    )
    id_session_2 = _id_session_depuis(r2)
    assert len(appels_ia) == 1, (
        "Le 2e import doit etre un HIT de cache (aucun nouvel appel IA), "
        f"vu {len(appels_ia)} appel(s)"
    )

    payload_2 = _payload_pour_session(client_d3, id_session_2)
    warnings_vm_2 = [
        w for w in (payload_2.get('warnings_ia') or [])
        if w.get('categorie') == 'validation_metier'
    ]
    assert len(warnings_vm_2) == 1, (
        "Au rejeu, le warning validation_metier ne doit exister qu'UNE fois "
        f"(recalcul frais, plus de copie cachee), vu {warnings_vm_2}"
    )

def test_d8_float_ou_none_espaces_unicode_alignes_sur_to_float_tolerant():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _float_ou_none
    from services.validations_metier import to_float_tolerant

    for espace in (' ', ' ', ' ', ' '):
        s = f"1{espace}234,56"
        assert _float_ou_none(s) == pytest.approx(1234.56), (
            f"_float_ou_none doit parser {s!r} (espace U+{ord(espace):04X})"
        )
        assert _float_ou_none(s) == to_float_tolerant(s)

    assert _float_ou_none('900') == 900.0
    assert _float_ou_none(900) == 900.0
    assert _float_ou_none('12,5') == 12.5
    assert _float_ou_none('abc') is None
    assert _float_ou_none(None) is None

def test_d9a_dates_legitimes_annee_brute_periodes_aucune_alerte():
    """Documentation retirée de la version publique."""
    from services.validations_metier import valider_donnees_extraction

    for valeur in (
        '2024-06-15',
        '15/06/2024',
        '29/02/2028',
        '2026-05-12T14:30:00',
        '2026/05/12',
        '2026.05.12',
        '06/2025',
        'juin 2025',
    ):
        alertes = valider_donnees_extraction({'date_debut': valeur})
        assert alertes == [], (
            f"AUCUNE alerte attendue pour la forme legitime {valeur!r}, "
            f"vu {alertes}"
        )

    assert valider_donnees_extraction({'annee_document': '2024'}) == []
    assert valider_donnees_extraction({'annee_document': 2024}) == []

    assert valider_donnees_extraction({'periode': '06/2025'}) == []

def test_d9b_montants_sains_aucune_alerte():
    from services.validations_metier import valider_donnees_extraction

    assert valider_donnees_extraction({'montant_eur': 900.0}) == []
    assert valider_donnees_extraction({'solde_coproprietaire_eur': 120.5}) == []
    assert valider_donnees_extraction({'montant_euros': '1 234,56'}) == []

    assert valider_donnees_extraction(
        {'solde_coproprietaire_eur': -85.2},
        texte_source='Solde crediteur en votre faveur.',
    ) == []

def test_d9c_auto_acceptation_nominale_inchangee(client_d3, db_d3, monkeypatch):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    from services.import_auto import definir_mode_import, lister_imports_auto

    monkeypatch.setattr(
        gic, 'analyser_document_extraction_pure',
        _mock_extraction_pure(_DONNEES_QUITTANCE_PARFAITE),
    )
    assert definir_mode_import(TYPE_QUITTANCE, 'auto') is True

    r = _poster_analyse(
        client_d3, TYPE_QUITTANCE, 'quittance_d9c.pdf',
        bien=db_d3['id_bien'], locataire=db_d3['id_locataire'],
    )
    assert r.status_code in (302, 303)
    assert '/documents/importer/preview/' in r.headers.get('Location', ''), (
        "La quittance parfaite doit desormais etre PREPAREE (condition 7 "
        f"du Lot S3), vu {r.headers.get('Location', '')}"
    )
    conn = sqlite3.connect(db_d3['db_path'])
    conn.row_factory = sqlite3.Row
    try:
        docs = conn.execute(
            "SELECT montant_cents FROM documents"
        ).fetchall()
    finally:
        conn.close()
    assert len(docs) == 0
    assert len(lister_imports_auto()) == 0

def _assert_preview_reponse(response, id_session, etat='confirmation'):
    """Documentation retirée de la version publique."""
    from bs4 import BeautifulSoup
    from urllib.parse import urlsplit
    assert response.status_code == 200
    form = BeautifulSoup(response.text, 'html.parser').select_one(
        f'form[data-carte-formulaire="import-sauvegarde-{id_session}"]')
    assert form is not None
    assert form['data-carte-etat-saisie'] == etat
    assert form.select_one('[name=id_session]')['value'] == id_session
    assert urlsplit(form['action']).path == '/documents/importer/sauvegarder'
    assert f'/documents/importer/preview/{id_session}/fichier' in response.text
