"""Documentation retirée de la version publique."""
import hashlib
import re
import sqlite3
from datetime import date, timedelta
from html import unescape

import pytest

from db import gestion
from routes import baux as baux_module

SOC = 'soc_3a'
LOC_A, LOC_B, LOC_C, LOC_N = 'L3A-A', 'L3A-B', 'L3A-C', 'L3A-N'
BIEN_VIDE, BIEN_SANS, BIEN_PERS = 'B3A-VIDE', 'B3A-SANS', 'B3A-PERS'
PAGES = ('/locataire/{l}/bail/echeance', '/locataire/{l}/acte-reconduction-tacite', '/locataire/{l}/bail/renouveler')
MARQUE = 'Bail reconstitué à partir de la fiche, non enregistré'

def _dates():
    fin = date.today() + timedelta(days=60)
    return (fin - timedelta(days=3 * 365)).isoformat(), fin.isoformat()

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        lignes = [dict(r) for r in c.execute(requete, params).fetchall()]
        c.commit()
        return lignes
    finally:
        c.close()

def _etat(db):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    try:
        etat = {}
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            lignes = sorted(repr(r) for r in c.execute(f'SELECT * FROM "{t}"').fetchall())
            etat[t] = (len(lignes), hashlib.md5(repr(lignes).encode()).hexdigest())
        return etat
    finally:
        c.close()

def _ecrit(avant, apres):
    return {t: (avant[t][0], apres[t][0]) for t in avant if avant[t] != apres[t]}

@pytest.fixture
def bd(db_test):
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI Temoin 3A', 0)", (SOC,))
    for id_bien, regime in ((BIEN_VIDE, 'Vide'), (BIEN_SANS, ''), (BIEN_PERS, 'Meublé')):
        c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, regime_location, loyer_hc_base, charges_base, "
                  "surface_m2, archive) VALUES (?, ?, ?, ?, 70000, 6000, 40.0, 0)", (id_bien, SOC, f'1 rue {id_bien}', regime))
    entree, fin = _dates()
    for id_loc, id_bien in ((LOC_A, BIEN_VIDE), (LOC_B, BIEN_SANS), (LOC_C, BIEN_PERS), (LOC_N, '')):
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                  "date_expiration_bail, statut_locataire, trimestre_irl_ref, loyer_hc_bail, charges_bail, depot_garantie, "
                  "loyer_hc_indexe, solde_report, charges_actuelles) VALUES (?, ?, ?, ?, ?, 'Actif', 'T4-2025', 70000, 6000, "
                  "123400, 71500, 0, 6100)", (id_loc, f'Pseudo {id_loc}', id_bien, entree, fin))
    c.execute("INSERT INTO baux (id_locataire, version, type_bail, statut, date_signature, date_debut, date_fin, notes, "
              "genere_app, loyer_hc_bail, charges_bail, depot_garantie_bail, regime_location) "
              "VALUES (?, 1, 'Nouveau', 'Actif', ?, ?, ?, 'Bail persiste temoin', 0, 70000, 6000, 70000, 'Meublé')",
              (LOC_C, entree, entree, fin))
    c.commit()
    c.close()
    return db_test

@pytest.fixture
def uploads(tmp_path, monkeypatch):
    dossier = tmp_path / 'televersements_temoin'
    dossier.mkdir()
    monkeypatch.setattr(baux_module, 'UPLOAD_DIR', str(dossier))
    return dossier

def _texte(reponse):
    return unescape(reponse.get_data(as_text=True))

def _flash(reponse, categorie='danger'):
    """Documentation retirée de la version publique."""
    blocs = re.findall(r'<div class="alert alert-%s[^"]*"[^>]*>(.*?)<button' % categorie, reponse.get_data(as_text=True), re.S)
    brut = ' '.join(blocs)
    return unescape(brut), [(unescape(h), unescape(t)) for h, t in re.findall(r'<a href="([^"]*)" class="alert-link">([^<]*)</a>', brut)]

def _geste(client, loc, retour='echeance', suivre=False):
    return client.post(f'/locataire/{loc}/bail/creer-depuis-fiche', data={'retour': retour}, follow_redirects=suivre)

def test_le_compteur_voit_une_ecriture(bd):
    avant = _etat(bd)
    assert gestion.materialiser_bail_legacy(LOC_A)
    assert _ecrit(avant, _etat(bd)) == {'baux': (1, 2), 'journal_audit': (avant['journal_audit'][0], avant['journal_audit'][0] + 1)}

@pytest.mark.parametrize('page', PAGES)
@pytest.mark.parametrize('loc', [LOC_A, LOC_B, LOC_N, LOC_C])
def test_v1_un_affichage_n_ecrit_rien(bd, app_test, page, loc):
    avant = _etat(bd)
    reponse = app_test.get(page.format(l=loc))
    assert reponse.status_code == 200, (page, loc, reponse.status_code)
    assert _ecrit(avant, _etat(bd)) == {}

@pytest.mark.parametrize('page', PAGES)
def test_v1_la_page_signale_le_bail_reconstitue_et_offre_le_geste(bd, app_test, page):
    html = _texte(app_test.get(page.format(l=LOC_A)))
    assert MARQUE in html and 'Créer le bail depuis la fiche' in html
    assert f'/locataire/{LOC_A}/bail/creer-depuis-fiche' in html

@pytest.mark.parametrize('page', PAGES)
def test_temoin_bail_persiste_page_sans_mention_ni_geste(bd, app_test, page):
    html = _texte(app_test.get(page.format(l=LOC_C)))
    assert MARQUE not in html and 'Créer le bail depuis la fiche' not in html
    assert 'Meublé' in html

def test_renouveler_champ_cache_du_bail_precedent_seulement_si_le_bail_existe(bd, app_test):
    reconstitue = app_test.get(PAGES[2].format(l=LOC_A)).get_data(as_text=True)
    assert 'name="id_bail_precedent"' not in reconstitue and 'value="None"' not in reconstitue
    id_c = _sql(bd, "SELECT id_bail FROM baux WHERE id_locataire = ?", (LOC_C,))[0]['id_bail']
    persiste = app_test.get(PAGES[2].format(l=LOC_C)).get_data(as_text=True)
    assert f'name="id_bail_precedent" value="{id_c}"' in persiste

@pytest.mark.parametrize('page,retour', [(PAGES[0], 'echeance'), (PAGES[1], 'reconduction'), (PAGES[2], 'renouveler')])
def test_le_bouton_porte_la_page_d_origine_et_le_jeton(bd, app_test, page, retour):
    html = app_test.get(page.format(l=LOC_A)).get_data(as_text=True)
    formulaire = re.search(r'<form[^>]*creer-depuis-fiche[^>]*>.*?</form>', html, re.S)
    assert formulaire and f'name="retour" value="{retour}"' in formulaire.group(0)
    assert 'name="csrf_token"' in formulaire.group(0)

def test_valeurs_du_bail_reconstitue_et_du_bail_ecrit_sont_celles_de_la_fiche(bd):
    """Documentation retirée de la version publique."""
    entree, fin = _dates()
    attendu = {'id_locataire': LOC_A, 'version': 1, 'type_bail': 'Importé', 'statut': 'Importé', 'date_signature': entree,
               'date_debut': entree, 'date_fin': fin, 'loyer_hc_bail': 70000, 'charges_bail': 6000,
               'depot_garantie_bail': 123400, 'regime_location': 'Vide', 'indice_revision_applicable': 'IRL',
               'genere_app': 0, 'id_bail_precedent': None, 'motif_renouvellement': '', 'chemin_fichier': '',
               'date_generation': date.today().isoformat()}
    reconstitue = gestion.get_bail_en_cours(LOC_A)
    for cle, valeur in attendu.items():
        assert reconstitue[cle] == valeur, ('reconstitué', cle)
    assert gestion.materialiser_bail_legacy(LOC_A)
    ecrit = gestion.get_bail_en_cours(LOC_A)
    for cle, valeur in attendu.items():
        assert ecrit[cle] == valeur, ('écrit', cle)

def test_parite_bail_reconstitue_et_bail_ecrit(bd):
    reconstitue = gestion.get_bail_en_cours(LOC_A)
    assert reconstitue['reconstitue'] is True and reconstitue['id_bail'] is None
    assert gestion.materialiser_bail_legacy(LOC_A)
    ecrit = gestion.get_bail_en_cours(LOC_A)
    assert 'reconstitue' not in ecrit and ecrit['id_bail']
    marqueurs = {'reconstitue', 'regime_a_renseigner', 'id_bien', 'id_bail'}
    for cle in set(reconstitue) - marqueurs:
        assert ecrit[cle] == reconstitue[cle], cle

    manquantes = set(ecrit) - set(reconstitue)
    assert 'id_bail' not in manquantes - {'id_bail'}
    for cle in manquantes - {'id_bail'}:
        assert ecrit[cle] in (None, '', 0, 1), (cle, ecrit[cle])

def test_aucune_ligne_existante_n_est_reecrite_par_la_lecture_ni_par_le_geste_d_un_autre_locataire(bd):
    avant = _sql(bd, "SELECT * FROM baux WHERE id_locataire = ?", (LOC_C,))
    for _ in range(3):
        assert gestion.get_bail_en_cours(LOC_C)['id_bail'] == avant[0]['id_bail']
    assert gestion.materialiser_bail_legacy(LOC_C) is None
    assert gestion.materialiser_bail_legacy(LOC_A)
    assert _sql(bd, "SELECT * FROM baux WHERE id_locataire = ?", (LOC_C,)) == avant

def test_v2_le_geste_ecrit_un_bail_et_une_ligne_de_journal(bd, app_test):
    avant = _etat(bd)
    reponse = _geste(app_test, LOC_A, suivre=True)
    assert reponse.status_code == 200
    assert 'Bail créé à partir de la fiche' in _texte(reponse)
    apres = _etat(bd)
    ecrit = _ecrit(avant, apres)
    assert set(ecrit) == {'baux', 'journal_audit'}, ecrit
    assert ecrit['baux'][1] - ecrit['baux'][0] == 1 and ecrit['journal_audit'][1] - ecrit['journal_audit'][0] == 1
    bail = _sql(bd, "SELECT * FROM baux WHERE id_locataire = ?", (LOC_A,))
    assert len(bail) == 1 and bail[0]['statut'] == 'Importé' and bail[0]['regime_location'] == 'Vide'
    journal = _sql(bd, "SELECT * FROM journal_audit WHERE entite_type = 'bail' AND entite_id = ?", (str(bail[0]['id_bail']),))
    assert len(journal) == 1 and journal[0]['type_action'] == 'creation' and LOC_A in journal[0]['description']

    assert MARQUE not in _texte(app_test.get(PAGES[0].format(l=LOC_A)))

def test_le_second_clic_ne_cree_rien(bd, app_test):
    _geste(app_test, LOC_A)
    avant = _etat(bd)
    reponse = _geste(app_test, LOC_A, suivre=True)
    assert 'Rien à créer' in _texte(reponse)
    assert _ecrit(avant, _etat(bd)) == {}

@pytest.mark.parametrize('retour,fragment', [('echeance', '/bail/echeance'), ('reconduction', '/acte-reconduction-tacite'),
                                             ('renouveler', '/bail/renouveler'), ('forge', '/bail/echeance'), ('', '/bail/echeance')])
def test_le_geste_revient_a_la_page_d_origine_liste_fermee(bd, app_test, retour, fragment):
    reponse = _geste(app_test, LOC_A, retour=retour)
    assert reponse.status_code == 302 and reponse.headers['Location'].split('?')[0].endswith(fragment)

def test_le_geste_en_navigation_unifiee_dit_succes_puis_refus(bd, app_test):
    entete = {'X-Navigation-Unifiee': '1'}
    succes = app_test.post(f'/locataire/{LOC_A}/bail/creer-depuis-fiche', data={'retour': 'renouveler'}, headers=entete)
    assert succes.status_code == 200 and succes.get_json()['etat'] == 'succes'
    assert succes.get_json()['destination'].split('?')[0].endswith(f'/locataire/{LOC_A}/baux')
    deja = app_test.post(f'/locataire/{LOC_A}/bail/creer-depuis-fiche', data={'retour': 'renouveler'}, headers=entete)
    assert deja.status_code == 422 and deja.get_json()['etat'] == 'refus'
    sans_regime = app_test.post(f'/locataire/{LOC_B}/bail/creer-depuis-fiche', data={'retour': 'echeance'}, headers=entete)
    assert sans_regime.status_code == 422 and sans_regime.get_json()['etat'] == 'refus'
    assert len(_sql(bd, "SELECT 1 FROM baux WHERE id_locataire = ?", (LOC_B,))) == 0

def test_le_geste_sur_un_locataire_inconnu_est_un_404(bd, app_test):
    avant = _etat(bd)
    assert _geste(app_test, 'L3A-INCONNU').status_code == 404
    assert _ecrit(avant, _etat(bd)) == {}

def test_le_geste_ne_cree_pas_de_bail_sans_les_deux_dates(bd, app_test):
    _sql(bd, "UPDATE locataires SET date_expiration_bail = '' WHERE id_locataire = ?", (LOC_A,))
    avant = _etat(bd)
    assert 'Rien à créer' in _texte(_geste(app_test, LOC_A, suivre=True))
    assert _ecrit(avant, _etat(bd)) == {}

def test_v2b_enregistrer_un_acte_sans_bail_est_refuse_zero_ecriture_puis_leve_par_le_geste(bd, app_test, uploads):
    avant = _etat(bd)
    reponse = app_test.post(f'/locataire/{LOC_A}/acte-reconduction-tacite/enregistrer', data={'indexation_appliquee': '0'},
                            follow_redirects=True)
    texte, liens = _flash(reponse)
    assert reponse.status_code == 200 and "rien n'a été écrit" in texte
    assert any(t == 'Créer le bail depuis la fiche' and h.split('?')[0].endswith(f'/locataire/{LOC_A}/acte-reconduction-tacite')
               for h, t in liens), liens
    assert _ecrit(avant, _etat(bd)) == {} and list(uploads.iterdir()) == []

    _geste(app_test, LOC_A, retour='reconduction')
    reponse = app_test.post(f'/locataire/{LOC_A}/acte-reconduction-tacite/enregistrer', data={'indexation_appliquee': '0'})
    assert reponse.status_code == 200 and reponse.content_type.startswith('application/vnd.openxmlformats')
    assert len(_sql(bd, "SELECT * FROM documents WHERE id_entite = ?", (LOC_A,))) == 1

def test_v2b_renouveler_sans_bail_est_refuse_zero_ecriture_puis_leve_par_le_geste(bd, app_test, monkeypatch):

    monkeypatch.setattr(baux_module, '_valider_dpe_bail', lambda *a, **k: None)
    donnees = {'date_debut': (date.today() + timedelta(days=61)).isoformat(),
               'date_fin': (date.today() + timedelta(days=61 + 3 * 365)).isoformat(), 'loyer_hc_bail': '700.00',
               'charges_bail': '60.00', 'depot_garantie_bail': '700.00', 'regime_location': 'Vide',
               'motif_renouvellement': 'Tacite'}
    avant = _etat(bd)
    reponse = app_test.post(f'/locataire/{LOC_A}/bail/renouveler', data=donnees, follow_redirects=True)
    texte, liens = _flash(reponse)
    assert reponse.status_code == 200 and "rien n'a été écrit" in texte
    assert any(t == 'Créer le bail depuis la fiche' and h.split('?')[0].endswith(f'/locataire/{LOC_A}/bail/renouveler')
               for h, t in liens), liens
    assert _ecrit(avant, _etat(bd)) == {}
    _geste(app_test, LOC_A, retour='renouveler')
    reponse = app_test.post(f'/locataire/{LOC_A}/bail/renouveler', data=dict(donnees, id_bail_precedent=str(
        _sql(bd, "SELECT id_bail FROM baux WHERE id_locataire = ?", (LOC_A,))[0]['id_bail'])))
    versions = sorted(b['version'] for b in _sql(bd, "SELECT version FROM baux WHERE id_locataire = ?", (LOC_A,)))
    assert reponse.status_code == 302 and versions == [1, 2], (reponse.status_code, versions)

@pytest.mark.parametrize('page', PAGES)
def test_v3_regime_vide_la_page_dit_a_renseigner_avec_le_lien_et_n_ecrit_rien(bd, app_test, page):
    avant = _etat(bd)
    html = _texte(app_test.get(page.format(l=LOC_B)))
    assert 'Régime du bien à renseigner' in html and f'/biens/{BIEN_SANS}/modifier' in html
    assert 'Créer le bail depuis la fiche' not in html
    assert _ecrit(avant, _etat(bd)) == {}
    assert gestion.get_bail_en_cours(LOC_B)['regime_location'] == ''

def test_v3_le_geste_est_refuse_zero_ecriture_avec_le_lien_du_bien_puis_leve(bd, app_test):
    avant = _etat(bd)
    texte, liens = _flash(_geste(app_test, LOC_B, suivre=True))
    assert "n'est pas renseigné" in texte and ('/biens/%s/modifier' % BIEN_SANS, 'Renseigner le régime du bien') in liens, liens
    assert _ecrit(avant, _etat(bd)) == {}
    _sql(bd, "UPDATE biens SET regime_location = 'Meublé' WHERE id_bien = ?", (BIEN_SANS,))
    assert 'Bail créé' in _texte(_geste(app_test, LOC_B, suivre=True))
    assert _sql(bd, "SELECT regime_location FROM baux WHERE id_locataire = ?", (LOC_B,))[0]['regime_location'] == 'Meublé'

def test_v3_enregistrer_et_renouveler_sans_regime_refus_avec_lien_du_bien(bd, app_test, uploads):
    avant = _etat(bd)
    for reponse in (app_test.post(f'/locataire/{LOC_B}/acte-reconduction-tacite/enregistrer', data={}, follow_redirects=True),
                    app_test.post(f'/locataire/{LOC_B}/bail/renouveler', data={'date_debut': '2030-01-01'}, follow_redirects=True)):
        texte, liens = _flash(reponse)
        assert "n'est pas renseigné" in texte and "rien n'a été écrit" in texte, texte
        assert ('/biens/%s/modifier' % BIEN_SANS, 'Renseigner le régime du bien') in liens, liens
    assert _ecrit(avant, _etat(bd)) == {}

def test_v3_locataire_sans_bien_le_lien_mene_a_sa_fiche(bd, app_test):
    html = _texte(app_test.get(PAGES[0].format(l=LOC_N)))
    assert 'Régime du bien à renseigner' in html and f'/locataires/{LOC_N}/modifier' in html
    avant = _etat(bd)
    texte, liens = _flash(_geste(app_test, LOC_N, suivre=True))
    assert "n'est pas renseigné" in texte and (f'/locataires/{LOC_N}/modifier', 'Affecter un bien au locataire') in liens, liens
    assert _ecrit(avant, _etat(bd)) == {}

def test_v3_la_fonction_leve_un_refus_nomme_et_n_ecrit_rien(bd):
    avant = _etat(bd)
    with pytest.raises(gestion.BailLegacyRefuse) as refus:
        gestion.materialiser_bail_legacy(LOC_B)
    assert refus.value.motif == 'regime_bien_vide' and refus.value.id_bien == BIEN_SANS
    assert _ecrit(avant, _etat(bd)) == {}

def test_v4_le_telechargement_n_ecrit_pas_de_bail(bd, app_test):
    avant = _etat(bd)
    reponse = app_test.post(f'/locataire/{LOC_A}/acte-reconduction-tacite/telecharger', data={'indexation_appliquee': '1'})
    assert reponse.status_code == 200 and reponse.content_type.startswith('application/vnd.openxmlformats')
    ecrit = _ecrit(avant, _etat(bd))
    assert 'baux' not in ecrit and 'documents' not in ecrit

    assert set(ecrit) <= {'journal_audit'}
    nouvelles = _sql(bd, "SELECT type_action FROM journal_audit ORDER BY id_action DESC LIMIT ?", (ecrit['journal_audit'][1] - ecrit['journal_audit'][0],)) if ecrit else []
    assert [n['type_action'] for n in nouvelles] == ['acte_reconduction_tacite_telecharger'] * len(nouvelles)

def test_le_global_jinja_get_bail_en_cours_est_retire(app_test):
    import app as flask_app
    assert 'get_bail_en_cours' not in flask_app.app.jinja_env.globals
    assert 'get_historique_baux' in flask_app.app.jinja_env.globals
