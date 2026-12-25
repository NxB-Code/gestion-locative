"""Documentation retirée de la version publique."""
import io
import re
import sqlite3
import threading
import time
from datetime import date, timedelta
from html.parser import HTMLParser
from urllib.parse import urlparse

import pytest

from db import gestion
from routes import baux as baux_module
from routes.locatif.regularisations_statut import STATUT_INITIAL  # noqa: F401  (même module que le guide)
from tests.test_ca3abis3a_lecture_sans_ecriture import (  # noqa: F401  (fixtures)
    bd, uploads, LOC_A, LOC_B, LOC_C, LOC_N, BIEN_VIDE, BIEN_SANS, _etat, _ecrit, _flash, _geste, _sql, _texte)
from tests.test_ca3abis3a_statut_regularisation import (  # noqa: F401
    reg, _poser_statut, HORS_LISTE)
from tests.test_regularisation_ajouter_rouvrir import ANNEE, ID_BIEN, ID_LOCATAIRE

NAV = {'X-Navigation-Unifiee': '1'}
LIEN_BIEN = ('/biens/%s/modifier' % BIEN_SANS, 'Renseigner le régime du bien')
LIEN_SANS_BIEN = ('/locataires/%s/modifier' % LOC_N, 'Affecter un bien au locataire')

def _docx(contenu):
    from docx import Document
    return '\n'.join(p.text for p in Document(io.BytesIO(contenu)).paragraphs)

def _fichiers(dossier):
    return sorted(str(p) for p in dossier.rglob('*') if p.is_file())

def _fin(bd_, loc):
    return date.fromisoformat(_sql(bd_, "SELECT date_expiration_bail AS f FROM locataires WHERE id_locataire=?", (loc,))[0]['f'])

def _periode_fin(bd_, loc, annees):
    return (_fin(bd_, loc) + timedelta(days=1)).replace(year=_fin(bd_, loc).year + annees).strftime('%d/%m/%Y')

def _poser_regime_bien_sans(bd_, regime):
    _sql(bd_, "UPDATE biens SET regime_location = ? WHERE id_bien = ?", (regime, BIEN_SANS))

@pytest.mark.parametrize('regime_bien', ['', '   '], ids=['vide', 'espaces'])
@pytest.mark.parametrize('loc,lien', [(LOC_B, LIEN_BIEN), (LOC_N, LIEN_SANS_BIEN)], ids=['bien-sans-regime', 'sans-bien'])
def test_c1_telecharger_sans_regime_refus_levable_sans_courrier_ni_ecriture(bd, app_test, loc, lien, regime_bien):
    _poser_regime_bien_sans(bd, regime_bien)
    avant = _etat(bd)
    r = app_test.post(f'/locataire/{loc}/acte-reconduction-tacite/telecharger', data={'indexation_appliquee': '0'})
    assert r.status_code == 302 and not r.content_type.startswith('application/vnd'), (r.status_code, r.content_type)
    suite = app_test.get(r.headers['Location'])
    texte, liens = _flash(suite)
    assert "n'est pas renseigné" in texte and "Aucun courrier n'a été produit" in texte, texte
    assert lien in liens, liens
    assert _ecrit(avant, _etat(bd)) == {}

@pytest.mark.parametrize('loc,lien', [(LOC_B, LIEN_BIEN), (LOC_N, LIEN_SANS_BIEN)], ids=['bien-sans-regime', 'sans-bien'])
def test_c1_enregistrer_sans_regime_refus_levable_aucun_fichier_aucun_document(bd, app_test, uploads, loc, lien):
    avant = _etat(bd)
    r = app_test.post(f'/locataire/{loc}/acte-reconduction-tacite/enregistrer', data={'indexation_appliquee': '0'},
                      follow_redirects=True)
    texte, liens = _flash(r)
    assert "n'est pas renseigné" in texte and "Aucun courrier n'a été produit" in texte, texte
    assert lien in liens, liens
    assert _ecrit(avant, _etat(bd)) == {} and _fichiers(uploads) == []

@pytest.mark.parametrize('loc,lien', [(LOC_B, LIEN_BIEN), (LOC_N, LIEN_SANS_BIEN)], ids=['bien-sans-regime', 'sans-bien'])
def test_c1_apercu_sans_regime_page_200_sans_periode_ni_bouton_avec_le_geste(bd, app_test, loc, lien):
    avant = _etat(bd)
    r = app_test.get(f'/locataire/{loc}/acte-reconduction-tacite')
    html = r.get_data(as_text=True)
    texte = _texte(r)
    assert r.status_code == 200
    assert 'id="refusReconductionRegime"' in html and f'href="{lien[0]}"' in html and lien[1] in texte, lien
    for fantome in ('3 ans', '3 an', 'art. 10', 'Nouvelle période de reconduction', 'boutonTelechargerEphemere',
                    'boutonTelechargerEnregistrer', 'Appliquer l\'indexation IRL'):
        assert fantome not in texte and fantome not in html, fantome
    assert _ecrit(avant, _etat(bd)) == {}

def test_c1_bail_enregistre_sans_regime_meme_refus_sur_les_trois_chemins(bd, app_test, uploads):
    """Documentation retirée de la version publique."""
    entree = _sql(bd, "SELECT date_entree_bail AS e FROM locataires WHERE id_locataire=?", (LOC_B,))[0]['e']
    _sql(bd, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_fin, regime_location) "
             "VALUES (?, 1, 'Nouveau', 'Actif', ?, ?, '')", (LOC_B, entree, _fin(bd, LOC_B).isoformat()))
    assert not gestion.get_bail_en_cours(LOC_B).get('reconstitue')
    avant = _etat(bd)
    html = app_test.get(f'/locataire/{LOC_B}/acte-reconduction-tacite').get_data(as_text=True)
    assert 'id="refusReconductionRegime"' in html and 'boutonTelechargerEphemere' not in html
    for chemin in ('telecharger', 'enregistrer'):
        r = app_test.post(f'/locataire/{LOC_B}/acte-reconduction-tacite/{chemin}', data={}, follow_redirects=True)
        texte, liens = _flash(r)
        assert "n'est pas renseigné" in texte and LIEN_BIEN in liens, (chemin, texte, liens)
    assert _ecrit(avant, _etat(bd)) == {} and _fichiers(uploads) == []

def test_c1_temoin_avec_regime_le_courrier_et_la_page_gardent_leur_duree(bd, app_test):
    """Documentation retirée de la version publique."""
    for loc, annees, article in ((LOC_A, 3, '10'), (LOC_C, 1, '25-7')):
        r = app_test.post(f'/locataire/{loc}/acte-reconduction-tacite/telecharger', data={'indexation_appliquee': '0'})
        assert r.content_type.startswith('application/vnd'), (loc, r.status_code)
        texte = _docx(r.get_data())
        assert _periode_fin(bd, loc, annees) in texte and f"Conformément à l'article {article}" in texte, (loc, texte[:800])
        page = app_test.get(f'/locataire/{loc}/acte-reconduction-tacite')
        assert page.status_code == 200 and 'refusReconductionRegime' not in page.get_data(as_text=True)
        assert 'boutonTelechargerEphemere' in page.get_data(as_text=True)

def test_c1_fonctions_aucune_duree_ni_regime_par_defaut(bd, app_test):
    assert baux_module._calculer_duree_reconduction_annees('') is None
    assert baux_module._calculer_duree_reconduction_annees('   ') is None
    assert baux_module._calculer_duree_reconduction_annees(None) is None
    assert baux_module._calculer_duree_reconduction_annees('Vide') == 3
    assert baux_module._calculer_duree_reconduction_annees(' Meublé ') == 1
    loc, bail, ctx = baux_module._construire_contexte_acte_reconduction(LOC_B)
    assert ctx['regime_location'] == '' and ctx['duree_annees'] is None and ctx['date_fin_nouvelle_periode'] == '', ctx
    for regime in ('', '   ', None):
        with pytest.raises(ValueError):
            baux_module._generer_acte_reconduction_tacite_docx(loc, bail, {**ctx, 'regime_location': regime})
    _, bail_a, ctx_a = baux_module._construire_contexte_acte_reconduction(LOC_A)
    assert ctx_a['regime_location'] == 'Vide' and ctx_a['duree_annees'] == 3
    for regime in ('', '   ', None):
        with pytest.raises(ValueError):
            baux_module._generer_acte_reconduction_tacite_docx(loc, bail_a, {**ctx_a, 'regime_location': regime})

    with pytest.raises(ValueError):
        baux_module._generer_acte_reconduction_tacite_docx(loc, bail_a, {**ctx_a, 'duree_annees': None})

def test_c1_le_contexte_ne_garde_pas_un_regime_fait_d_espaces(bd, app_test):
    """Documentation retirée de la version publique."""
    _poser_regime_bien_sans(bd, '   ')
    assert baux_module._construire_contexte_acte_reconduction(LOC_B)[2]['regime_location'] == ''
    entree = _sql(bd, "SELECT date_entree_bail AS e FROM locataires WHERE id_locataire=?", (LOC_B,))[0]['e']
    _sql(bd, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_fin, regime_location) "
             "VALUES (?, 1, 'Nouveau', 'Actif', ?, ?, '   ')", (LOC_B, entree, _fin(bd, LOC_B).isoformat()))
    assert baux_module._construire_contexte_acte_reconduction(LOC_B)[2]['regime_location'] == ''
    _poser_regime_bien_sans(bd, ' Meublé ')
    ctx = baux_module._construire_contexte_acte_reconduction(LOC_B)[2]
    assert ctx['regime_location'] == 'Meublé' and ctx['duree_annees'] == 1, ctx

def test_c1_le_refus_ne_se_contente_pas_d_un_regime_apres_nettoyage(bd, app_test):
    """Documentation retirée de la version publique."""
    loc, bail, ctx = baux_module._construire_contexte_acte_reconduction(LOC_B)
    with app_test.application.test_request_context():
        for regime in ('', '   ', None):
            lien = baux_module._lien_regime_reconduction(LOC_B, loc, bail, {**ctx, 'regime_location': regime})
            assert lien == (LIEN_BIEN[0], LIEN_BIEN[1]), (regime, lien)
        assert baux_module._lien_regime_reconduction(LOC_B, loc, bail, {**ctx, 'regime_location': 'Vide'}) is None

class _Blocs(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__()
        self.formulaires, self._form, self._bloc, self._prof = [], None, None, 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form':
            self._form = {'attrs': attrs, 'blocs': []}
            self.formulaires.append(self._form)
        elif self._form is not None and 'data-carte-confirmation' in attrs and self._bloc is None:
            self._bloc, self._prof = {'balises': set(), 'liens': [], 'texte': ''}, 0
            self._form['blocs'].append(self._bloc)
        if self._bloc is not None:
            self._prof += 1
            self._bloc['balises'].add(tag)
            if tag == 'a':
                self._bloc['liens'].append([attrs.get('href'), ''])

    def handle_endtag(self, tag):
        if self._bloc is not None:
            self._prof -= 1
            if self._prof == 0:
                self._bloc = None

    def handle_data(self, data):
        if self._bloc is not None and self._bloc['liens']:
            self._bloc['liens'][-1][1] += data

def _acceptable_par_le_js(reponse, nav_id, chemin, lien):
    """Documentation retirée de la version publique."""
    corps = reponse.get_json()
    assert reponse.status_code == 422 and corps['etat'] == 'refus'
    assert corps['formulaire'] == nav_id and corps['action'] == chemin and corps['methode'] == 'POST'
    analyse = _Blocs()
    analyse.feed(corps['formulaire_html'])
    sources = [f for f in analyse.formulaires if f['attrs'].get('data-nav-formulaire') == nav_id]
    assert len(sources) == 1, analyse.formulaires
    assert urlparse(sources[0]['attrs'].get('action') or '').path == chemin
    blocs = sources[0]['blocs']
    assert len(blocs) == 1 and blocs[0]['balises'] <= {'div', 'a'}, blocs
    assert [(h, t.strip()) for h, t in blocs[0]['liens']] == [lien], blocs[0]['liens']
    assert lien[0].startswith('/') and not lien[0].startswith('//')
    return corps

def _texte_brut(messages):
    for m in messages:
        assert not re.search(r'[<>]|&#?\w+;', m), f'HTML brut dans un message affiché par textContent : {m!r}'

def _poster_nav(client, url, nav_id, data=None):
    return client.post(url, data={**(data or {}), 'nav_formulaire': nav_id}, headers={**NAV, 'X-Nav-Formulaire': nav_id})

def test_c3_geste_refuse_sans_regime_texte_brut_et_lien_du_bien(bd, app_test):
    avant = _etat(bd)
    r = _poster_nav(app_test, f'/locataire/{LOC_B}/bail/creer-depuis-fiche', f'creer:{LOC_B}', {'retour': 'echeance'})
    corps = _acceptable_par_le_js(r, f'creer:{LOC_B}', f'/locataire/{LOC_B}/bail/creer-depuis-fiche', LIEN_BIEN)
    _texte_brut(corps['messages'])
    assert any("n'est pas renseigné" in m for m in corps['messages']), corps['messages']
    assert _ecrit(avant, _etat(bd)) == {}
    r = _poster_nav(app_test, f'/locataire/{LOC_N}/bail/creer-depuis-fiche', f'creer:{LOC_N}')
    _acceptable_par_le_js(r, f'creer:{LOC_N}', f'/locataire/{LOC_N}/bail/creer-depuis-fiche', LIEN_SANS_BIEN)

@pytest.mark.parametrize('url,nav_id,page_du_geste', [
    ('/locataire/{l}/bail/renouveler', 'bail_renouveler:1:{l}', '/locataire/{l}/bail/renouveler'),
    ('/locataire/{l}/acte-reconduction-tacite/enregistrer', 'acte:{l}', '/locataire/{l}/acte-reconduction-tacite')],
    ids=['renouveler', 'enregistrer'])
def test_c3_bail_a_creer_texte_brut_et_lien_vers_le_geste(bd, app_test, uploads, monkeypatch, url, nav_id, page_du_geste):
    monkeypatch.setattr(baux_module, '_valider_dpe_bail', lambda *a, **k: None)
    avant = _etat(bd)
    chemin, nav_id = url.format(l=LOC_A), nav_id.format(l=LOC_A)
    r = _poster_nav(app_test, chemin, nav_id, {'indexation_appliquee': '0', 'date_debut': '2030-01-01'})
    corps = _acceptable_par_le_js(r, nav_id, chemin, (page_du_geste.format(l=LOC_A), 'Créer le bail depuis la fiche'))
    _texte_brut(corps['messages'])
    assert any("rien n'a été écrit" in m for m in corps['messages']), corps['messages']
    assert _ecrit(avant, _etat(bd)) == {} and _fichiers(uploads) == []

def test_c3_refus_dpe_meme_mecanisme_texte_brut_et_lien_du_document(app_test, db_test):
    from tests.test_lot_b10_dpe_validite import _semer
    id_bail = _semer(db_test, '2017-12-31')
    chemin, nav_id = f'/bail/{id_bail}/signer', f'bail_signer:{id_bail}'
    classique = app_test.post(chemin, data={'date_signature': '2026-09-27'})
    texte_classique, liens_classiques = _flash(app_test.get(classique.headers['Location']))
    assert 'DPE expiré' in texte_classique and len(liens_classiques) == 1, (texte_classique, liens_classiques)
    lien = liens_classiques[0]
    r = _poster_nav(app_test, chemin, nav_id, {'date_signature': '2026-09-27'})
    corps = _acceptable_par_le_js(r, nav_id, chemin, lien)
    _texte_brut(corps['messages'])
    assert any('DPE expiré' in m for m in corps['messages']), corps['messages']

def test_c3_hors_navigation_unifiee_le_flash_garde_son_lien_et_aucune_reponse_json(bd, app_test):
    """Documentation retirée de la version publique."""
    r = app_test.post(f'/locataire/{LOC_B}/bail/creer-depuis-fiche', data={'retour': 'echeance'})
    assert r.status_code == 302 and not r.is_json
    texte, liens = _flash(app_test.get(r.headers['Location']))
    assert LIEN_BIEN in liens and "n'est pas renseigné" in texte

def test_c3_en_navigation_unifiee_aucun_flash_ne_reste_pour_la_page_suivante(bd, app_test):
    _poster_nav(app_test, f'/locataire/{LOC_B}/bail/creer-depuis-fiche', f'creer:{LOC_B}')
    with app_test.session_transaction() as sess:
        assert not sess.get('_flashes'), sess.get('_flashes')

def _semer_locataires_guide(bd_, ids):
    c = sqlite3.connect(bd_)
    for id_loc in ids:
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                  "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, "
                  "solde_report, charges_actuelles) VALUES (?, ?, ?, ?, '', 'Actif', 50000, 5000, "
                  "50000, 50000, 0, 5000)", (id_loc, f'Temoin {id_loc}', ID_BIEN, f'{ANNEE}-01-01'))
        for m in range(1, 13):
            c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                      "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
                      "VALUES (?, ?, ?, 50000, 5000, 55000, 55000, 'Soldé')", (f'TX-{id_loc}-{m:02d}', f'{ANNEE}-{m:02d}', id_loc))
    c.commit()
    c.close()

def _ligne(id_loc, statut, cr='300.00'):
    return {f'ca_{id_loc}': '600.00', f'cr_{id_loc}': cr, f'statut_{id_loc}': statut, f'notes_{id_loc}': ''}

def _resume(reponse):
    """Documentation retirée de la version publique."""
    m = re.search(r'<div class="alert (alert-(?:warning|success)) d-flex align-items-center">(.*?)</div>\s*</div>',
                  reponse.get_data(as_text=True), re.S)
    assert m, 'bloc de résumé introuvable'
    return m.group(1), _texte_brut_html(m.group(2))

def _texte_brut_html(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()

def test_c2_resume_du_guide_statut_forge_dit_le_statut_et_vire_a_l_orange(reg, app_test):
    _semer_locataires_guide(reg, ['LOC-R2-B'])
    _poster = {'annee': str(ANNEE), 'id_locataire': [ID_LOCATAIRE, 'LOC-R2-B'], **_ligne(ID_LOCATAIRE, 'Zzz'),
               **_ligne('LOC-R2-B', 'A régulariser'), f'id_reg_{ID_LOCATAIRE}': f'REG-{ANNEE}-{ID_LOCATAIRE}'}
    classe, resume = _resume(app_test.post('/regularisation/guide', data=_poster, follow_redirects=True))
    assert classe == 'alert-warning', 'coche verte sous un bandeau rouge (piège 4.5)'
    assert "1 ligne(s) écartée(s) car leur statut n'est pas proposé" in resume, resume
    assert 'montant inexploitable' not in resume and 'ignorée' not in resume, resume

def test_c2_deux_causes_deux_lignes_du_resume_chacune_comptee_a_part(reg, app_test):
    """Documentation retirée de la version publique."""
    _semer_locataires_guide(reg, ['LOC-R2-B', 'LOC-R2-C'])
    donnees = {'annee': str(ANNEE), 'id_locataire': [ID_LOCATAIRE, 'LOC-R2-B', 'LOC-R2-C'],
               **_ligne(ID_LOCATAIRE, 'Zzz'), f'id_reg_{ID_LOCATAIRE}': f'REG-{ANNEE}-{ID_LOCATAIRE}',
               **_ligne('LOC-R2-B', 'A régulariser', cr='abc'), **_ligne('LOC-R2-C', 'A régulariser')}
    classe, resume = _resume(app_test.post('/regularisation/guide', data=donnees, follow_redirects=True))
    assert classe == 'alert-warning'
    assert "1 ligne(s) écartée(s) car leur statut n'est pas proposé" in resume, resume
    assert '1 ligne(s) écartée(s) pour montant inexploitable' in resume, resume
    assert '1 régularisation(s) créée(s)' in resume, resume
    assert _sql(reg, "SELECT id_locataire FROM regularisations_charges WHERE id_locataire LIKE 'LOC-R2-%'") == [
        {'id_locataire': 'LOC-R2-C'}]

def test_c2_temoin_montant_illisible_seul_garde_son_message(reg, app_test):
    _semer_locataires_guide(reg, ['LOC-R2-B', 'LOC-R2-C'])
    donnees = {'annee': str(ANNEE), 'id_locataire': ['LOC-R2-B', 'LOC-R2-C'],
               **_ligne('LOC-R2-B', 'A régulariser', cr='abc'), **_ligne('LOC-R2-C', 'A régulariser')}
    classe, resume = _resume(app_test.post('/regularisation/guide', data=donnees, follow_redirects=True))
    assert classe == 'alert-warning' and '1 ligne(s) écartée(s) pour montant inexploitable' in resume, resume
    assert 'statut' not in resume.replace('Statut', ''), resume

def test_c4_double_clic_un_bail_un_journal_le_second_clic_ne_cree_rien(bd, monkeypatch):
    origine = gestion.bail_legacy_depuis_fiche

    def lente(conn, id_locataire):
        resultat = origine(conn, id_locataire)
        time.sleep(0.4)
        return resultat

    monkeypatch.setattr(gestion, 'bail_legacy_depuis_fiche', lente)
    resultats, erreurs = [], []

    def clic():
        try:
            resultats.append(gestion.materialiser_bail_legacy(LOC_A))
        except Exception as exc:            # noqa: BLE001
            erreurs.append(repr(exc))

    fils = [threading.Thread(target=clic) for _ in range(2)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert erreurs == [], erreurs
    assert sorted(resultats, key=lambda x: (x is not None, x or 0))[0] is None and sum(x is not None for x in resultats) == 1, resultats
    assert len(_sql(bd, "SELECT id_bail FROM baux WHERE id_locataire = ?", (LOC_A,))) == 1
    assert len(_sql(bd, "SELECT id_action FROM journal_audit WHERE entite_type = 'bail'")) == 1
