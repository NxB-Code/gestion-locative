"""Documentation retirée de la version publique."""
import io
import logging
import os
import re
import sqlite3
import warnings
from html.parser import HTMLParser

import pytest

def _seed_locataire_triennale(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-B9', 'SCI B9', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('BIEN-B9', 'SOC-B9', '1 rue B9', 40, 0)")
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                 "statut_locataire, periodicite_revision, archive) "
                 "VALUES ('LOC-B9', 'Dupont B9', 'BIEN-B9', 'Actif', 'Triennale', 0)")
    conn.commit()
    conn.close()

def _migrer(db_path):
    from db import schema
    conn = sqlite3.connect(db_path)
    try:
        schema._migrate(conn)
        conn.commit()
    finally:
        conn.close()

def _periodicite(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT periodicite_revision FROM locataires WHERE id_locataire='LOC-B9'").fetchone()[0]
    finally:
        conn.close()

def test_migration_periodicite_triennale_devient_annuelle_et_journalise(db_test, caplog):
    """Documentation retirée de la version publique."""
    _seed_locataire_triennale(db_test)
    with caplog.at_level(logging.INFO):
        _migrer(db_test)
    assert _periodicite(db_test) == 'Annuelle'
    assert any("1 locataire(s) corrigé(s) de 'Triennale' vers 'Annuelle'" in m for m in caplog.messages), caplog.messages

def test_migration_periodicite_branche_erreur_journalise_sans_nameerror(db_test, caplog):
    """Documentation retirée de la version publique."""
    _seed_locataire_triennale(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("CREATE TRIGGER trg_b9_refus BEFORE UPDATE OF periodicite_revision ON locataires "
                 "WHEN NEW.periodicite_revision = 'Annuelle' BEGIN SELECT RAISE(ABORT, 'refus b9'); END")
    conn.commit()
    conn.close()
    with caplog.at_level(logging.INFO):
        _migrer(db_test)
    assert _periodicite(db_test) == 'Triennale'
    assert any('Migration periodicite' in m and 'refus b9' in m for m in caplog.messages), caplog.messages

def test_aucun_appel_logging_nu_sans_import_dans_une_fonction():
    """Documentation retirée de la version publique."""
    import ast
    import glob
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fautes = []
    for chemin in glob.glob(os.path.join(racine, '**', '*.py'), recursive=True):
        rel = os.path.relpath(chemin, racine)
        if rel.startswith(('tests', 'Verifications')):
            continue
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', SyntaxWarning)
            arbre = ast.parse(open(chemin, encoding='utf-8-sig').read())

        def _importe_logging(noeud):
            return any(isinstance(n, ast.Import) and any(a.name == 'logging' and a.asname is None for a in n.names)
                       for n in ast.walk(noeud))
        if any(isinstance(n, ast.Import) and any(a.name == 'logging' and a.asname is None for a in n.names)
               for n in arbre.body):
            continue
        for fonc in (n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            emploi = [m.lineno for m in ast.walk(fonc) if isinstance(m, ast.Attribute)
                      and isinstance(m.value, ast.Name) and m.value.id == 'logging']
            if emploi and not _importe_logging(fonc):
                fautes.append(f'{rel}:{fonc.name}:{emploi[0]}')
    assert not fautes, f'logging employe sans etre lie : {fautes}'

def _seed_bien(db_path, id_bien):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-B9P', 'SCI B9P', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES (?, 'SOC-B9P', '2 rue B9', 40, 0)", (id_bien,))
    conn.commit()
    conn.close()

def _nb_photos(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM photos_bien").fetchone()[0]
    finally:
        conn.close()

def _fichiers_hors(racine_photos, tmp_path):
    """Documentation retirée de la version publique."""
    hors = []
    racine = os.path.realpath(str(racine_photos))
    for dossier, _sous, noms in os.walk(str(tmp_path)):
        for nom in noms:
            if nom.endswith('.png') and not os.path.realpath(dossier).startswith(racine):
                hors.append(os.path.join(dossier, nom))
    return hors

@pytest.fixture
def racine_photos(tmp_path, monkeypatch):
    racine = tmp_path / 'uploads' / 'photos_biens'
    racine.mkdir(parents=True)
    import routes.biens as rb
    monkeypatch.setattr(rb, 'UPLOAD_DIR_PHOTOS', str(racine))
    return racine

def _envoi(client, url):
    return client.post(url, data={'photos': (io.BytesIO(b'\x89PNG\r\n\x1a\n' + b'\0' * 16), 'a.png'),
                                  'categorie': 'Général'},
                       content_type='multipart/form-data')

def test_photo_upload_nominal_ecrit_sous_le_dossier_du_bien(app_test, db_test, racine_photos, tmp_path):
    _seed_bien(db_test, 'BIEN-B9')
    rep = _envoi(app_test, '/biens/BIEN-B9/photos/upload')
    assert rep.status_code in (302, 303)
    ecrits = list((racine_photos / 'BIEN-B9').glob('*_a.png'))
    assert len(ecrits) == 1
    assert _nb_photos(db_test) == 1
    assert _fichiers_hors(racine_photos, tmp_path) == []

def test_photo_upload_identifiant_antislash_existant_en_base_refuse_sans_ecriture(
        app_test, db_test, racine_photos, tmp_path):
    """Documentation retirée de la version publique."""
    _seed_bien(db_test, '..\\..\\x')
    rep = _envoi(app_test, '/biens/..%5C..%5Cx/photos/upload')
    assert rep.status_code == 404
    assert _fichiers_hors(racine_photos, tmp_path) == []
    assert _nb_photos(db_test) == 0

def test_photo_upload_identifiant_inexistant_refuse(app_test, db_test, racine_photos, tmp_path):
    rep = _envoi(app_test, '/biens/INCONNU-B9/photos/upload')
    assert rep.status_code == 404
    assert not (racine_photos / 'INCONNU-B9').exists()
    assert _nb_photos(db_test) == 0

@pytest.mark.parametrize('cas', ['remontee_slash', 'absolu_windows', 'point_point'])
def test_photo_upload_identifiants_non_routables_refuses_par_la_vue(
        app_test, db_test, racine_photos, tmp_path, cas):
    """Documentation retirée de la version publique."""
    import routes.biens as rb
    from werkzeug.exceptions import NotFound
    id_bien = {
        'remontee_slash': '../x',
        'absolu_windows': str(tmp_path / 'absolu'),
        'point_point': '..',
    }[cas]
    _seed_bien(db_test, id_bien)
    with app_test.application.test_request_context(
            '/biens/x/photos/upload', method='POST',
            data={'photos': (io.BytesIO(b'\x89PNG\r\n\x1a\n'), 'a.png')},
            content_type='multipart/form-data'):
        with pytest.raises(NotFound):
            rb.bien_photos_upload(id_bien)
    assert _fichiers_hors(racine_photos, tmp_path) == []
    assert _nb_photos(db_test) == 0

def _inserer_photo(db_path, id_bien, chemin):
    conn = sqlite3.connect(db_path)
    cur = conn.execute("INSERT INTO photos_bien (id_bien, nom_fichier, chemin_fichier) VALUES (?, 'p.png', ?)",
                       (id_bien, chemin))
    conn.commit()
    ident = cur.lastrowid
    conn.close()
    return ident

def test_photo_afficher_sert_un_fichier_du_dossier_et_refuse_hors_dossier(
        app_test, db_test, racine_photos, tmp_path):
    _seed_bien(db_test, 'BIEN-B9S')
    dedans = racine_photos / 'BIEN-B9S' / '1_p.png'
    dedans.parent.mkdir()
    dedans.write_bytes(b'\x89PNG\r\n\x1a\n' + b'\1' * 8)
    dehors = tmp_path / 'secret.png'
    dehors.write_bytes(b'SECRET')
    ok = _inserer_photo(db_test, 'BIEN-B9S', str(dedans))
    ko = _inserer_photo(db_test, 'BIEN-B9S', str(dehors))
    ko_rel = _inserer_photo(db_test, 'BIEN-B9S', '..\\..\\secret.png')
    assert app_test.get(f'/biens/photo/{ok}').status_code == 200
    assert app_test.get(f'/biens/photo/{ko}').status_code == 404
    assert app_test.get(f'/biens/photo/{ko_rel}').status_code == 404

CHARGE = '<img src=x onerror=alert(1)>'

class _Balise(HTMLParser):
    def __init__(self):
        super().__init__()
        self.span = None

    def handle_starttag(self, tag, attrs):
        if tag == 'span' and 'js-completude-bien' in (dict(attrs).get('class') or ''):
            self.span = dict(attrs)

def _rendre_infobulle(app_test, manquants):
    from flask import render_template_string
    completude = {'documents_attendus': 3, 'documents_presents': 1, 'pourcentage': 33,
                  'niveau': 'rouge', 'liste_manquants': manquants}
    with app_test.application.test_request_context('/biens/BIEN-B9/modifier'):
        html = render_template_string(
            "{% include '_documents_niveau3_tab.html' %}",
            documents_niveau3=[], contexte_entite='bien', id_entite='BIEN-B9', nb_direct=0, nb_multi=0,
            locataires_du_bien=[], documents_orphelins=[], retour_url='/', completude_bien=completude,
            carte_interne=False)
    p = _Balise()
    p.feed(html)
    return html, p.span

def test_infobulle_completude_echappe_les_libelles(app_test):
    html, span = _rendre_infobulle(app_test, [CHARGE, 'Bail'])
    assert span is not None
    assert '<img src=x' not in html, 'le libelle est rendu comme une balise'
    assert span.get('data-bs-html') != 'true', "l'infobulle est interpretee comme du HTML"
    assert CHARGE in span['title']
    assert span['title'].startswith('Complétude : 1 / 3 documents obligatoires')
    assert 'Bail' in span['title']

def test_infobulle_completude_guillemet_ne_sort_pas_de_l_attribut(app_test):
    html, span = _rendre_infobulle(app_test, ['" onmouseover="alert(1)'])
    assert 'onmouseover' not in span
    assert '" onmouseover="' not in html

def test_infobulle_completude_sans_manquant(app_test):
    html, span = _rendre_infobulle(app_test, [])
    assert span['title'] == 'Complétude : 1 / 3 documents obligatoires'

def test_dashboard_n_a_plus_de_docs_form_context():
    import routes.dashboard as d
    assert not hasattr(d, '_docs_form_context')

def _texte(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()

def _mention_rendue(client):
    """Documentation retirée de la version publique."""
    gabarit = client.application.jinja_env.get_template('_mention_art23_decompte.html')
    attendu = _texte(gabarit.render(mention_famille='vide'))
    assert len(attendu) > 200 and all(f in attendu for f in FRAGMENTS_ART23)
    return attendu

FRAGMENTS_ART23 = (
    "un mois avant la régularisation",
    "pièces justificatives sont tenues à disposition du locataire pendant six mois "
    "à compter de l'envoi du présent décompte",
)

def _seed_regul(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc1', 'SCI Test', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES ('bien1', 'soc1', '1 rue Test', 50, 0)")
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, type_charges, "
                 "statut_locataire, archive) VALUES ('loc1', 'Dupont Jean', 'bien1', 'Provision', 'Actif', 0)")
    conn.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, "
                 "charges_reelles, ecart, statut, archive) VALUES ('REG-2024-loc1', 2024, 'loc1', 60000, 51000, "
                 "-9000, 'A regulariser', 0)")

    conn.execute("INSERT INTO regularisation_lignes (id_reg, ordre, poste, recuperable, montant_total_syndic, "
                 "quote_part_locataire) VALUES ('REG-2024-loc1', 0, 'eau_froide', 1, 51000, 51000)")
    conn.commit()
    conn.close()

def test_decompte_pdf_rendu_porte_la_mention_art23(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_regul(db_test)
    from xhtml2pdf import pisa
    vu = {}
    vrai = pisa.CreatePDF

    def _espion(src, *a, **k):
        vu['html'] = src.decode('utf-8') if isinstance(src, bytes) else src
        return vrai(src, *a, **k)
    monkeypatch.setattr(pisa, 'CreatePDF', _espion)
    rep = app_test.get('/regularisation/REG-2024-loc1/decompte/pdf')
    assert rep.status_code == 200 and rep.data.startswith(b'%PDF')
    texte = _texte(vu['html'])
    for fragment in FRAGMENTS_ART23:
        assert fragment in texte, fragment
    assert _mention_rendue(app_test) in texte
    assert 'consultables à votre demande' not in texte

def test_notice_et_decompte_partagent_la_meme_mention(app_test, db_test):
    _seed_regul(db_test)
    rep = app_test.get('/regularisation/REG-2024-loc1/notice')
    assert rep.status_code == 200
    texte = _texte(rep.get_data(as_text=True))
    for fragment in FRAGMENTS_ART23:
        assert fragment in texte, fragment
    assert _mention_rendue(app_test) in texte
