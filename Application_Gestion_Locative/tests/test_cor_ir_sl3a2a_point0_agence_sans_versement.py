"""Documentation retirée de la version publique."""
import html as html_lib
import inspect
import re
import sqlite3
from datetime import date

import pytest

from db.biens_prets_gratuits import lire_prets_gratuits
from db.core import fetchall, get_db_context
from db.fiscal import get_synthese_2044, moteur_ir
from db.fiscal.moteur_ir import calculer_ir
from db.fiscal_preparation import get_preparation_fiscale
from db.gestionnaires import get_gestionnaires_par_bien

SOC = 'SCI-AGENCE'
BIEN = 'B-AGENCE'
ANNEE = 2025
ADRESSE = '12 rue Fictive'
CODE = 'agence_sans_versement'
LIEN_SAISIE = '/gestion-deleguee/versement/nouveau'

EN_COURS = ("12 rue Fictive est confié à une agence et aucun versement n'est saisi pour 2025 : "
            "ses loyers ne sont pas comptés dans la déclaration.")
TERMINE = ("12 rue Fictive a été confié à une agence jusqu'au {fin} et aucun versement n'est saisi pour 2025 : "
           "ses loyers ne sont pas comptés dans la déclaration.")

def _plancher(db, annee='2024'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    try:
        conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', ?, '')", (annee,))
        conn.commit()
    finally:
        conn.close()

def _ok(reponse):
    assert reponse.status_code in (302, 303), reponse.get_data(as_text=True)[:400]

def _societe(app, ident=SOC, regime='IR', regime_2026='2072-IR', forme='SCI'):
    _ok(app.post('/societes/ajouter', data={
        'id_societe': ident, 'nom_societe': 'SCI ' + ident, 'forme_juridique': forme, 'regime_fiscal': regime,
        'regime_fiscal_2026': regime_2026, 'mode_suivi_defaut': 'suivi_complet', 'siren': '123456789', 'nb_parts_total': '100'}))

def _associe(app, ident=SOC):
    _ok(app.post(f'/societes/{ident}/associes/enregistrer', data={
        'nom_complet': 'A.A.', 'qualite': 'Associe', 'nb_parts': '100', 'statut': 'Actif', 'date_entree': '',
        'date_sortie': '', 'numero_fiscal': '2222222222221'}))

def _bien(app, ident=SOC, id_bien=BIEN, delegue=True):
    donnees = {'id_societe': ident, 'id_bien': id_bien, 'adresse_complete': ADRESSE, 'adresse_numero_rue': ADRESSE,
               'adresse_code_postal': '99100', 'adresse_ville': 'Phoenix', 'type_lot': 'Appartement',
               'regime_location': 'Vide', 'statut_bien': 'Loué'}
    if delegue:
        donnees.update({'gestion_deleguee': '1', 'gestionnaire_nom': 'Agence fictive'})
    _ok(app.post('/biens/ajouter', data=donnees))

def _gestionnaire(app):
    _ok(app.post('/gestionnaires/ajouter', data={'nom': 'Agence fictive', 'forme_juridique': 'Agence indépendante',
                                                   'statut': 'Actif'}))
    return fetchall("SELECT id_gestionnaire FROM gestionnaires")[0]['id_gestionnaire']

def _mandat(app, id_gest, debut, type_mandat='gestion_locative', id_bien=BIEN):
    avant = len(get_gestionnaires_par_bien(id_bien, actifs_seulement=False))
    _ok(app.post(f'/biens/{id_bien}/gestionnaires/lier', data={
        'id_gestionnaire': id_gest, 'date_debut_mandat': debut, 'type_mandat': type_mandat}))
    assert len(get_gestionnaires_par_bien(id_bien, actifs_seulement=False)) == avant + 1

def _horloge(jour):
    """Documentation retirée de la version publique."""
    class _DateFixe(date):
        @classmethod
        def today(cls):
            return jour
    return _DateFixe

def _fin_mandat(app, monkeypatch, id_gest, debut, fin, id_bien=BIEN):
    monkeypatch.setattr('routes.gestionnaires.date', _horloge(date.fromisoformat(fin)))
    _ok(app.post(f'/biens/{id_bien}/gestionnaires/{id_gest}/delier', data={'date_debut_mandat': debut}))
    assert [m['date_fin_mandat'] for m in get_gestionnaires_par_bien(id_bien, actifs_seulement=False)] == [fin]

def _versement(app, id_gest, brut='800.00', honoraires='80.00', net='720.00', debut='2025-03-01', fin='2025-03-31',
               jour='2025-04-05'):
    avant = len(fetchall("SELECT id_versement FROM versements_gestionnaire"))
    _ok(app.post('/gestion-deleguee/versement/nouveau', data={
        'id_bien': BIEN, 'id_gestionnaire': id_gest, 'date_versement': jour, 'periode_debut': debut, 'periode_fin': fin,
        'loyer_brut_encaisse': brut, 'honoraires_gestionnaire': honoraires, 'autres_retenues': '0.00',
        'montant_net_recu': net, 'motif_ecart': ''}))
    assert len(fetchall("SELECT id_versement FROM versements_gestionnaire")) == avant + 1

def _taxe_fonciere(app, ident=SOC):
    _ok(app.post('/depenses/ajouter', data={
        'date_depense': '2025-10-15', 'montant': '2000,00', 'categorie': 'Taxe foncière', 'libelle': 'Taxe foncière',
        'id_societe': ident, 'id_bien': BIEN, 'fournisseur': '', 'reference': '', 'sans_numero': '1', 'notes': '',
        'recuperable': '0', 'id_ligne_bancaire': '', 'part_teom': '0'}))

def _reintegration(app, ident=SOC):
    _ok(app.post(f'/fiscal/2072/{ident}/reintegration', data={'annee': str(ANNEE), 'confirmer': '1', 'montant': '0'}))

def _semer(app, db, delegue=True, mandat=('2025-01-01', 'gestion_locative'), complet=True):
    """Documentation retirée de la version publique."""
    _plancher(db)
    _societe(app)
    _associe(app)
    _bien(app, delegue=delegue)
    id_gest = _gestionnaire(app)
    if mandat:
        _mandat(app, id_gest, mandat[0], mandat[1])
    if complet:
        _taxe_fonciere(app)
        _reintegration(app)
    return id_gest

def _points(annee=ANNEE, soc=SOC):
    return [a for a in calculer_ir(soc, annee)['temoins']['alertes_provisoires'] if a['code'] == CODE]

def _codes_preparation(soc=SOC):
    return [d['code'] for d in get_preparation_fiscale(soc, ANNEE)['details_manques']]

def _plat(texte):
    return ' '.join(html_lib.unescape(texte).replace('\xa0', ' ').split())

def _bloc_point(page):
    m = re.search(r'<div[^>]*data-alerte="' + CODE + r'".*?</div>', page, re.S)
    assert m, "le point " + CODE + " n'est pas sur la page"
    return m.group(0)

def test_rouge_attendu_un_bien_en_agence_sans_versement_rend_la_preparation_non_prete(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_gest = _semer(app_test, db_test)
    prep = get_preparation_fiscale(SOC, ANNEE)
    assert prep['statut'] != 'prete'
    assert CODE in _codes_preparation()
    assert EN_COURS in prep['alertes']
    _versement(app_test, id_gest)
    prep = get_preparation_fiscale(SOC, ANNEE)
    assert calculer_ir(SOC, ANNEE)['lignes']['211'] == 80000
    assert (prep['statut'], prep['manques'], prep['alertes']) == ('prete', [], [])
    assert CODE not in _codes_preparation()

def test_le_point_porte_sa_forme_complete(app_test, db_test):
    _semer(app_test, db_test)
    (point,) = _points()
    assert point == {'code': CODE, 'nombre': 1, 'montant': 0, 'message': EN_COURS, 'lien': LIEN_SAISIE,
                     'libelle_lien': moteur_ir.LIBELLE_LIEN_SAISIE_VERSEMENT, 'id_bien': BIEN}
    assert 'information' not in point

def test_la_2044_de_repli_porte_le_meme_point(app_test, db_test):
    _semer(app_test, db_test)
    points = [a for a in get_synthese_2044(SOC, ANNEE)['alertes_provisoires'] if a['code'] == CODE]
    assert [p['message'] for p in points] == [EN_COURS]

def test_la_page_2072_et_l_attestation_portent_le_point(app_test, db_test):
    _semer(app_test, db_test)
    page = app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)
    bloc = _bloc_point(page)
    assert EN_COURS in _plat(bloc) and f'href="{LIEN_SAISIE}"' in bloc
    id_associe = fetchall("SELECT id_associe FROM associes WHERE id_societe = ?", (SOC,))[0]['id_associe']
    attestation = app_test.get(f'/fiscal/2072/{SOC}/attestation/{id_associe}?annee={ANNEE}').get_data(as_text=True)
    assert 'data-testid="attestation-provisoire"' in attestation
    assert f'data-alerte="{CODE}"' in attestation and EN_COURS in _plat(attestation)

def test_un_versement_leve_le_point_partout(app_test, db_test):
    id_gest = _semer(app_test, db_test)
    _versement(app_test, id_gest)
    assert _points() == []
    page = app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)
    assert f'data-alerte="{CODE}"' not in page
    id_associe = fetchall("SELECT id_associe FROM associes WHERE id_societe = ?", (SOC,))[0]['id_associe']
    attestation = app_test.get(f'/fiscal/2072/{SOC}/attestation/{id_associe}?annee={ANNEE}').get_data(as_text=True)
    assert 'data-testid="attestation-provisoire"' not in attestation

def test_un_versement_a_zero_leve_le_point(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_gest = _semer(app_test, db_test)
    _versement(app_test, id_gest, brut='0.00', honoraires='0.00', net='0.00')
    assert calculer_ir(SOC, ANNEE)['temoins']['gestion_deleguee']['nb_versements'] == 1
    assert calculer_ir(SOC, ANNEE)['lignes']['211'] == 0
    assert _points() == []

def test_un_versement_d_une_autre_annee_ne_leve_pas(app_test, db_test):
    id_gest = _semer(app_test, db_test, mandat=('2024-01-01', 'gestion_locative'))
    _versement(app_test, id_gest, debut='2024-03-01', fin='2024-03-31', jour='2024-04-05')
    assert calculer_ir(SOC, 2024)['temoins']['gestion_deleguee']['nb_versements'] == 1
    assert [p['message'] for p in _points()] == [EN_COURS]

AUCUN = None

SUITE_RECOUVREMENT = (" Ce bien a un mandat de recouvrement en cours : sa fiche ne permet de renseigner le mandat de gestion locative "
                      "qu'après la fin de ce mandat.")
CAS_MANDAT = [

    ('fin_le_31_12_de_l_annee_precedente', '2024-03-01', '2024-12-31', 'gestion_locative', False, AUCUN),
    ('fin_le_1er_janvier_de_l_annee', '2024-03-01', '2025-01-01', 'gestion_locative', False, ('termine', '01/01/2025')),
    ('debut_le_31_12_de_l_annee', '2025-12-31', None, 'gestion_locative', False, ('en_cours',)),
    ('debut_le_1er_janvier_suivant', '2026-01-01', None, 'gestion_locative', False, AUCUN),
    ('mandat_ouvert_depuis_l_annee_precedente', '2024-06-01', None, 'gestion_locative', False, ('en_cours',)),
    ('mandat_termine_en_cours_d_annee', '2025-01-01', '2025-06-30', 'gestion_locative', False, ('termine', '30/06/2025')),
    ('recouvrement_seul', '2025-01-01', None, 'recouvrement', False, AUCUN),
    ('autre_seul', '2025-01-01', None, 'autre', False, AUCUN),
    ('recouvrement_avec_drapeau', '2025-01-01', None, 'recouvrement', True, ('en_cours_recouvrement',)),
    ('drapeau_sans_ligne', None, None, None, True, ('en_cours',)),
]

@pytest.mark.parametrize('cas', CAS_MANDAT, ids=[c[0] for c in CAS_MANDAT])
def test_bornes_du_mandat(app_test, db_test, monkeypatch, cas):
    """Documentation retirée de la version publique."""
    _, debut, fin, type_mandat, drapeau, attendu = cas
    id_gest = _semer(app_test, db_test, delegue=drapeau, mandat=(debut, type_mandat) if debut else None, complet=False)
    if fin:
        _fin_mandat(app_test, monkeypatch, id_gest, debut, fin)
    messages = [p['message'] for p in _points()]
    if attendu is None:
        assert messages == []
    elif attendu[0] == 'en_cours':
        assert messages == [EN_COURS]
    elif attendu[0] == 'en_cours_recouvrement':
        assert messages == [EN_COURS + SUITE_RECOUVREMENT]
    else:
        assert messages == [TERMINE.format(fin=attendu[1])]

def test_mandat_termine_sans_lien(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    id_gest = _semer(app_test, db_test, mandat=('2025-01-01', 'gestion_locative'))
    _fin_mandat(app_test, monkeypatch, id_gest, '2025-01-01', '2025-06-30')
    (point,) = _points()
    assert point['message'] == TERMINE.format(fin='30/06/2025')
    assert point['lien'] == '' and point['libelle_lien'] == ''
    bloc = _bloc_point(app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True))
    assert LIEN_SAISIE not in bloc and TERMINE.format(fin='30/06/2025') in _plat(bloc)

LIEN_FICHE = f'/biens/{BIEN}/modifier#accordion-gestionnaire'

@pytest.mark.parametrize('mandat, fin', [(None, None), (('2025-01-01', 'recouvrement'), '2025-06-30')],
                         ids=['drapeau_sans_ligne', 'drapeau_et_recouvrement_termine'])
def test_drapeau_sans_mandat_de_gestion_le_lien_mene_a_la_saisie_du_mandat(app_test, db_test, monkeypatch, mandat, fin):
    """Documentation retirée de la version publique."""
    id_gest = _semer(app_test, db_test, mandat=mandat, complet=False)
    if fin:
        _fin_mandat(app_test, monkeypatch, id_gest, mandat[0], fin)
    (point,) = _points()
    assert point['message'] == EN_COURS
    assert point['lien'] == LIEN_FICHE and point['libelle_lien'] == 'Renseigner le mandat de gestion'
    page = app_test.get(point['lien'].split('#')[0])
    assert page.status_code == 200
    texte = page.get_data(as_text=True)
    assert 'id="accordion-gestionnaire"' in texte
    assert 'id="formBienGestionnaireLier"' in texte and 'name="date_debut_mandat"' in texte
    bloc = _bloc_point(app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True))
    assert f'href="{LIEN_FICHE}"' in bloc and 'Renseigner le mandat de gestion' in bloc and LIEN_SAISIE not in bloc

@pytest.mark.parametrize('type_mandat', ['recouvrement', 'autre'], ids=['recouvrement_en_cours', 'autre_en_cours'])
def test_drapeau_et_mandat_d_un_autre_type_en_cours_aucun_lien(app_test, db_test, type_mandat):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, mandat=('2025-01-01', type_mandat), complet=False)
    (point,) = _points()

    suite = {'recouvrement': ("Ce bien a un mandat de recouvrement en cours : sa fiche ne permet de renseigner le mandat de gestion "
                              "locative qu'après la fin de ce mandat."),
             'autre': ("Ce bien a un autre mandat en cours : sa fiche ne permet de renseigner le mandat de gestion locative "
                       "qu'après la fin de ce mandat.")}[type_mandat]
    complet = EN_COURS + ' ' + suite
    assert point['message'] == complet
    assert point['lien'] == '' and point['libelle_lien'] == ''
    bloc = _bloc_point(app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True))
    assert complet in _plat(bloc) and EN_COURS in _plat(bloc)
    assert LIEN_FICHE not in bloc and LIEN_SAISIE not in bloc and 'Renseigner le mandat de gestion' not in _plat(bloc)
    fiche = app_test.get(f'/biens/{BIEN}/modifier')
    assert fiche.status_code == 200
    assert 'id="formBienGestionnaireLier"' not in fiche.get_data(as_text=True)

def test_mandat_en_cours_garde_saisir_un_versement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, complet=False)
    (point,) = _points()
    assert point['lien'] == LIEN_SAISIE and point['libelle_lien'] == 'Saisir un versement'

def test_deux_mandats_dont_un_en_cours_gardent_le_texte_en_cours(app_test, db_test, monkeypatch):
    id_gest = _semer(app_test, db_test, mandat=('2025-01-01', 'gestion_locative'), complet=False)
    _fin_mandat(app_test, monkeypatch, id_gest, '2025-01-01', '2025-06-30')
    _mandat(app_test, id_gest, '2025-07-01')
    assert [p['message'] for p in _points()] == [EN_COURS]

def test_un_bien_prete_toute_l_annee_n_a_pas_de_point(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, complet=False)
    assert len(_points()) == 1
    _ok(app_test.post(f'/biens/{BIEN}/pret-gratuit', data={'date_debut': '2025-01-01', 'date_fin': '', 'occupant': 'Occupant fictif'}))
    with get_db_context() as conn:
        assert BIEN in lire_prets_gratuits(conn, SOC, ANNEE)
    assert _points() == []

def test_un_bien_archive_avant_l_annee_n_a_pas_de_point(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(app_test, db_test, complet=False)
    assert len(_points(2100)) == 1
    _ok(app_test.post(f'/biens/{BIEN}/supprimer'))
    assert fetchall("SELECT archive FROM biens WHERE id_bien = ?", (BIEN,)) == [{'archive': 1}]
    assert _points(2100) == []

@pytest.mark.parametrize('regime,regime_2026,forme', [('LMNP', 'LMNP-BIC', 'SARL'), ('IS', '2065-IS', 'SAS')])
def test_lmnp_et_is_inchanges(app_test, db_test, regime, regime_2026, forme):
    soc = 'SOC-AUTRE'
    _plancher(db_test)
    _societe(app_test, soc, regime, regime_2026, forme)
    _bien(app_test, soc)
    _mandat(app_test, _gestionnaire(app_test), '2025-01-01')
    assert _points(soc=soc) == []
    assert CODE not in _codes_preparation(soc)

def test_le_point_ne_lit_que_par_les_lecteurs_existants():
    """Documentation retirée de la version publique."""
    fonction = inspect.getsource(moteur_ir._points_agence_sans_versement)
    assert 'fetchall' not in fonction and 'SELECT' not in fonction and 'execute' not in fonction
    assert 'get_gestionnaires_par_bien(id_bien, actifs_seulement=False)' in fonction
    appel = inspect.getsource(moteur_ir.calculer_ir)
    assert "biens_avec_versement_annee=set(gestion['par_bien'])" in appel
    assert 'bien_gestionnaires' not in inspect.getsource(moteur_ir)

@pytest.mark.parametrize('valeur', ['20250501', '2025-05-01T10:00', 'x2025-05-01', '2025-13-01', ''])
def test_une_date_de_mandat_illisible_ne_se_lit_pas_comme_une_date(valeur):
    """Documentation retirée de la version publique."""
    assert moteur_ir._date_iso_stricte(valeur) is None
    assert moteur_ir._date_iso_stricte('2025-05-01') == '2025-05-01'

@pytest.mark.parametrize('debut,fin', [('20250501', ''), ('2025-01-01', '31/12/2025')])
def test_une_date_illisible_garde_le_point_leve(debut, fin):
    """Documentation retirée de la version publique."""
    assert moteur_ir._mandat_agence_touche_l_annee(
        {'type_mandat': 'gestion_locative', 'date_debut_mandat': debut, 'date_fin_mandat': fin}, 2025) is True
