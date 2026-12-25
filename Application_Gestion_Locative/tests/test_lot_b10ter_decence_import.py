"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date, timedelta

import pytest

from db.gestion import renouveler_bail_tacite
from services.decence_energetique import (
    CALENDRIER_DECENCE, classe_interdite, date_effet_interdiction, message_interdiction, zone_decence)
from services.generation_bail import CONSIGNE_IMPORT, valider_reglementaire_bail
from tests._aides_app_test import semer_dpe_valide
from tests.test_lot_b10_dpe_validite import _doc, _messages_flash, _semer, _statut_bail
from tests.test_lot_b6_sauvegarde_avant_migration import _sql                       # noqa: F401
from tests.test_revision_irl_serie import contrat, horloge_fixee                    # noqa: F401
from tests.test_lot_b8quater import _g1, _journal

AUJOURDHUI = date(2026, 9, 27)

def _texte(client):
    return ' | '.join(re.sub(r'<[^>]+>', ' ', m) for m in _messages_flash(client))

def _nb_baux_importes(db_path):
    with sqlite3.connect(db_path) as conn:
        return conn.execute("SELECT COUNT(*) FROM baux WHERE statut='Importé'").fetchone()[0]

def _sans_dpe(db_path):
    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM documents WHERE id_document='DOC-B10'")

def _page(reponse):
    """Documentation retirée de la version publique."""
    import html
    return html.unescape(re.sub(r'<[^>]+>', ' ', reponse.get_data(as_text=True)))

def _importer(client, date_signature):
    return client.post('/locataire/LOC-B10/baux/importer',
                       data={'date_debut': '2026-01-01', 'date_fin': '2029-01-01',
                             'date_signature': date_signature})

@pytest.mark.usefixtures('horloge_dpe')
@pytest.mark.parametrize('signature', ['2026-09-27', '2026-09-28', '2027-01-15'],
                         ids=['aujourd-hui', 'demain', 'futur'])
def test_import_date_du_jour_ou_future_sans_dpe_est_refuse(app_test, db_test, signature):
    _semer(db_test, '2022-06-08')
    _sans_dpe(db_test)
    avant = _nb_baux_importes(db_test)
    r = _importer(app_test, signature)
    assert r.status_code in (200, 422)
    assert _nb_baux_importes(db_test) == avant
    texte = _page(r)
    assert 'DPE manquant' in texte
    assert 'Importer un bail signé' not in texte

@pytest.mark.usefixtures('horloge_dpe')
def test_import_de_la_veille_sans_dpe_est_accepte(app_test, db_test):
    _semer(db_test, '2022-06-08')
    _sans_dpe(db_test)
    _importer(app_test, '2026-09-26')
    assert _nb_baux_importes(db_test) == 1
    assert 'DPE' not in _texte(app_test)

@pytest.mark.usefixtures('horloge_dpe')
def test_import_du_jour_avec_dpe_valide_est_accepte(app_test, db_test):
    _semer(db_test, '2025-01-01')
    _importer(app_test, '2026-09-27')
    assert _nb_baux_importes(db_test) == 1

@pytest.mark.usefixtures('horloge_dpe')
def test_import_du_jour_avec_dpe_sans_date_donne_le_geste_de_la_fiche(app_test, db_test):
    _semer(db_test, '')
    r = _importer(app_test, '2026-09-27')
    assert _nb_baux_importes(db_test) == 0
    html = r.get_data(as_text=True)
    assert 'DPE de validité inconnue' in html and '/documents/DOC-B10/modifier' in html

@pytest.mark.usefixtures('horloge_dpe')
@pytest.mark.parametrize('signature', ['', '   ', 'pas-une-date'], ids=['vide', 'blancs', 'texte'])
def test_import_sans_date_de_signature_nomme_le_champ(app_test, db_test, signature):
    _semer(db_test, '2025-01-01')
    r = _importer(app_test, signature)
    assert r.status_code in (200, 422)
    assert _nb_baux_importes(db_test) == 0
    texte = _page(r)
    assert 'Date de signature requise' in texte and '« Date de signature »' in texte
    assert "« Date de signature » du formulaire d'import" in texte

    page = app_test.get('/locataire/LOC-B10/baux/importer').get_data(as_text=True)
    assert 'Date de signature' in page and 'name="date_signature"' in page

@pytest.mark.usefixtures('horloge_dpe')
def test_la_consigne_d_import_ne_promet_plus_l_absence_de_controle():
    assert 'sans contrôle' not in CONSIGNE_IMPORT
    assert 'Importer un bail signé' in CONSIGNE_IMPORT and "antérieur à aujourd'hui" in CONSIGNE_IMPORT

LIGNES = [(zone, classe, effet) for zone, table in CALENDRIER_DECENCE.items() for classe, effet in table.items()]
TERRITOIRE_DE = {'metropole': 'continental', 'outre_mer': 'article73'}

def test_la_table_est_celle_du_texte():
    assert CALENDRIER_DECENCE == {
        'metropole': {'G': date(2025, 1, 1), 'F': date(2028, 1, 1), 'E': date(2034, 1, 1)},
        'outre_mer': {'G': date(2028, 1, 1), 'F': date(2031, 1, 1)},
    }

@pytest.mark.parametrize('zone,classe,effet', LIGNES, ids=[f'{z}-{c}' for z, c, _ in LIGNES])
def test_chaque_ligne_en_frontiere_plus_ou_moins_un_jour(zone, classe, effet):
    territoire = TERRITOIRE_DE[zone]
    assert classe_interdite(classe, effet - timedelta(days=1), territoire) == (False, effet)
    assert classe_interdite(classe, effet, territoire) == (True, effet)
    assert classe_interdite(classe, effet + timedelta(days=1), territoire) == (True, effet)

@pytest.mark.parametrize('classe', ['A', 'B', 'C', 'D', '', ' ', 'x', None])
def test_les_classes_non_visees_ne_sont_jamais_interdites(classe):
    for territoire in ('continental', 'article73', None):
        assert classe_interdite(classe, date(2099, 1, 1), territoire)[0] is False

@pytest.mark.parametrize('territoire', ['continental', 'corse', None, '', 'inconnu'],
                         ids=['continental', 'corse', 'none', 'vide', 'inconnu'])
def test_hors_article_73_le_calendrier_est_celui_de_la_metropole(territoire):
    assert zone_decence(territoire) == 'metropole'
    assert date_effet_interdiction('G', territoire) == date(2025, 1, 1)

def test_article_73_seul_prend_le_calendrier_outre_mer():
    assert zone_decence('article73') == 'outre_mer'
    assert date_effet_interdiction('G', 'article73') == date(2028, 1, 1)
    assert date_effet_interdiction('F', 'article73') == date(2031, 1, 1)
    assert date_effet_interdiction('E', 'article73') is None

@pytest.mark.usefixtures('horloge_dpe')
@pytest.mark.parametrize('classe,territoire,acte,interdit', [
    ('G', 'continental', '2024-12-31', False), ('G', 'continental', '2025-01-01', True),
    ('G', 'article73', '2025-01-01', False), ('G', 'article73', '2027-12-31', False),
    ('G', 'article73', '2028-01-01', True),
    ('F', 'continental', '2027-12-31', False), ('F', 'continental', '2028-01-01', True),
    ('F', 'article73', '2030-12-31', False), ('F', 'article73', '2031-01-01', True),
    ('E', 'continental', '2033-12-31', False), ('E', 'continental', '2034-01-01', True),
    ('E', 'article73', '2033-12-31', False), ('E', 'article73', '2034-01-01', False),
    ('F', None, '2028-01-01', True), ('D', 'continental', '2099-01-01', False),
], ids=lambda v: str(v).replace('-', '')[:12] if not isinstance(v, bool) else str(v))
def test_le_refus_du_bail_applique_la_table_a_la_date_de_l_acte(classe, territoire, acte, interdit):
    dpe = _doc('2021-07-01')
    loc = {'date_signature': acte, 'territoire_irl': territoire}
    erreur = valider_reglementaire_bail('B', {'dpe_classe': classe}, dpe, loc)
    assert ('Interdiction de location' in (erreur or '')) is interdit, erreur

@pytest.mark.usefixtures('horloge_dpe')
def test_le_message_dit_le_calendrier_retenu():
    dpe = _doc('2021-07-01')
    om = valider_reglementaire_bail('B', {'dpe_classe': 'G'}, dpe,
                                    {'date_signature': '2028-01-01', 'territoire_irl': 'article73'})
    assert "calendrier de l'outre-mer" in om and 'depuis le 01/01/2028' in om
    inconnu = valider_reglementaire_bail('B', {'dpe_classe': 'G'}, dpe, {'date_signature': '2026-09-27'})
    assert 'territoire du contrat IRL non renseigné' in inconnu and 'depuis le 01/01/2025' in inconnu
    connu = valider_reglementaire_bail('B', {'dpe_classe': 'G'}, dpe,
                                       {'date_signature': '2026-09-27', 'territoire_irl': 'continental'})
    assert 'territoire' not in connu and 'outre-mer' not in connu
    assert message_interdiction('F', date(2028, 1, 1), 'corse').endswith('art. 160).')

@pytest.mark.usefixtures('horloge_dpe')
def test_sans_date_d_acte_la_classe_s_apprecie_a_aujourd_hui():
    dpe = _doc('2021-07-01')
    assert 'Interdiction' in valider_reglementaire_bail('B', {'dpe_classe': 'G'}, dpe, {})
    assert 'Interdiction' not in (valider_reglementaire_bail('B', {'dpe_classe': 'F'}, dpe, {}) or '')

@pytest.mark.usefixtures('horloge_dpe')
def test_signature_lit_le_territoire_du_contrat_irl(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_bail = _semer(db_test, '2021-07-01')
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE biens SET dpe_classe='G' WHERE id_bien='BIEN-B10'")
        conn.execute("INSERT INTO contrats_revision_irl(id_locataire, territoire) VALUES ('LOC-B10','continental')")
    app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2027-12-31'})
    assert _statut_bail(db_test, id_bail) != 'Signé' and 'Interdiction' in _texte(app_test)
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE contrats_revision_irl SET territoire='article73' WHERE id_locataire='LOC-B10'")
    app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': '2027-12-31'})
    assert _statut_bail(db_test, id_bail) == 'Signé'

def _reconduction(contrat, classe, expiration, territoire='continental'):
    _g1(contrat, classe=classe, expiration=expiration, regime_contrat='2016-03-01')
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE contrats_revision_irl SET territoire=? WHERE id_locataire='LA'", (territoire,))

@pytest.mark.parametrize('classe,expiration,territoire,avertit', [
    ('G', '2024-12-31', 'continental', False), ('G', '2025-01-01', 'continental', True),
    ('G', '2025-01-01', 'article73', False),
    ('F', '2025-01-01', 'continental', False),
    ('D', '2025-01-01', 'continental', False),
], ids=['g-veille', 'g-jour-j', 'g-outre-mer', 'f-pas-encore', 'd-jamais'])
def test_la_reconduction_avertit_sans_refuser(contrat, horloge_fixee, classe, expiration, territoire, avertit):
    _reconduction(contrat, classe, expiration, territoire)
    nouvelle = renouveler_bail_tacite('LA')
    assert nouvelle
    description = _journal(contrat, 'renouvellement_bail')[0][0]
    assert ('AVERTISSEMENT (non bloquant)' in description) is avertit
    if avertit:
        assert f'classé DPE {classe}' in description and 'Interdiction de location' in description

def test_l_ecran_de_reconduction_affiche_l_avertissement(contrat, horloge_fixee, app_test):
    _reconduction(contrat, 'G', '2025-01-01')
    r = app_test.post('/renouvellement/LA/appliquer', follow_redirects=True)
    texte = r.get_data(as_text=True)
    assert 'Bail renouvelé tacitement' in texte
    assert 'AVERTISSEMENT (non bloquant)' in texte and 'Interdiction de location' in texte

def test_reconduction_d_un_logement_de_classe_conforme_n_affiche_rien(contrat, horloge_fixee, app_test):
    _reconduction(contrat, 'D', '2025-01-01')
    texte = app_test.post('/renouvellement/LA/appliquer', follow_redirects=True).get_data(as_text=True)
    assert 'Bail renouvelé tacitement' in texte and 'AVERTISSEMENT' not in texte

@pytest.mark.usefixtures('horloge_dpe')
def test_import_futur_retient_la_piece_valide_a_la_date_de_la_signature(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2022-01-01')
    with sqlite3.connect(db_test) as conn:
        conn.execute("""INSERT INTO documents(id_document, type_entite, id_entite, type_document,
                     nom_fichier, date_emission, date_expiration, statut)
                     VALUES ('DOC-B10-X', 'bien', 'BIEN-B10', 'diagnostic_dpe', 'dpe-x.pdf',
                             '2026-01-01', '2027-01-01', 'Valide')""")
    _importer(app_test, '2028-01-01')
    assert _nb_baux_importes(db_test) == 1

@pytest.mark.usefixtures('horloge_dpe')
@pytest.mark.parametrize('classe,territoire,acte,signe', [
    ('F', 'continental', '2028-01-01', False), ('F', 'article73', '2028-01-01', True),
    ('F', 'article73', '2030-12-31', True), ('F', 'article73', '2031-01-01', False),
    ('E', 'continental', '2034-01-01', False),
], ids=['f-metropole', 'f-om-2028', 'f-om-veille', 'f-om-jour-j', 'e-jour-j'])
def test_signature_applique_le_calendrier_f_et_e_par_territoire(app_test, db_test, classe, territoire, acte, signe):
    id_bail = _semer(db_test, '2021-07-01')
    with sqlite3.connect(db_test) as conn:
        conn.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='BIEN-B10'", (classe,))
        conn.execute("INSERT INTO contrats_revision_irl(id_locataire, territoire) VALUES ('LOC-B10', ?)", (territoire,))
    app_test.post(f'/bail/{id_bail}/signer', data={'date_signature': acte})
    assert (_statut_bail(db_test, id_bail) == 'Signé') is signe

def _avertissement(db_path, classe, reconduction, territoire):
    from db.gestion import _avertissement_decence_reconduction
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("UPDATE contrats_revision_irl SET territoire=? WHERE id_locataire='LA'", (territoire,))
        return _avertissement_decence_reconduction(conn, 'LA', classe, reconduction)

@pytest.mark.parametrize('classe,reconduction,territoire,attendu', [
    ('F', date(2027, 12, 31), 'continental', False), ('F', date(2028, 1, 1), 'continental', True),
    ('E', date(2033, 12, 31), 'continental', False), ('E', date(2034, 1, 1), 'continental', True),
    ('F', date(2030, 12, 31), 'article73', False), ('F', date(2031, 1, 1), 'article73', True),
    ('G', date(2027, 12, 31), 'article73', False), ('G', date(2028, 1, 1), 'article73', True),
    ('D', date(2099, 1, 1), 'continental', False),
], ids=['f-veille', 'f-jour-j', 'e-veille', 'e-jour-j', 'f-om-veille', 'f-om-jour-j', 'g-om-veille', 'g-om-jour-j', 'd'])
def test_avertissement_de_reconduction_suit_le_calendrier(contrat, horloge_fixee, classe, reconduction, territoire, attendu):
    texte = _avertissement(contrat, classe, reconduction, territoire)
    assert bool(texte) is attendu
    if attendu:
        assert texte.startswith('AVERTISSEMENT (non bloquant)') and f'classé DPE {classe}' in texte

def _categories_flash(client):
    with client.session_transaction() as sess:
        return [(cat, re.sub(r'<[^>]+>', ' ', str(msg))) for cat, msg in sess.get('_flashes', [])]

def test_avertissement_de_reconduction_est_un_warning_pas_une_erreur(contrat, horloge_fixee, app_test):
    _reconduction(contrat, 'G', '2025-01-01')
    app_test.post('/renouvellement/LA/appliquer')
    flashes = _categories_flash(app_test)
    assert ('success', "Bail renouvelé tacitement jusqu'au 2028-01-01.") in [(c, m.strip()) for c, m in flashes]         or any(c == 'success' and 'Bail renouvelé tacitement' in m for c, m in flashes)
    assert [c for c, m in flashes if 'AVERTISSEMENT (non bloquant)' in m] == ['warning']
    assert not any(c == 'danger' for c, _ in flashes)

def test_reconduction_de_tous_les_baux_avertit_aussi(contrat, horloge_fixee, app_test):
    _reconduction(contrat, 'G', '2025-01-01')
    app_test.post('/renouvellement/appliquer-tous')
    flashes = _categories_flash(app_test)
    avertissements = [(c, m) for c, m in flashes if 'AVERTISSEMENT (non bloquant)' in m]
    assert len(avertissements) == 1 and avertissements[0][0] == 'warning'
    assert not any(c == 'danger' for c, _ in flashes)
