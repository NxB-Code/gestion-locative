"""Documentation retirée de la version publique."""
import io
import sqlite3
from datetime import date, timedelta

import pytest

from db import gestion
from routes.locatif.regularisations_statut import statut_a_ecrire
from tests.test_ca3abis3a_lecture_sans_ecriture import (  # noqa: F401  (fixtures)
    bd, uploads, LOC_A, LOC_B, LOC_C, LOC_N, BIEN_VIDE, BIEN_SANS, PAGES, MARQUE, _etat, _ecrit, _texte, _sql)
from tests.test_ca3abis3a_statut_regularisation import (  # noqa: F401
    reg, _poser_statut, _statut_en_base, _etat_regularisations, _post_guide, HORS_LISTE, DE_LA_LISTE)
from tests.test_regularisation_ajouter_rouvrir import ANNEE, ID_BIEN, ID_LOCATAIRE

NAV = {'X-Navigation-Unifiee': '1'}

def test_r1_journal_en_echec_aucun_bail_ecrit(bd):
    _sql(bd, "CREATE TRIGGER t_rel_journal BEFORE INSERT ON journal_audit WHEN NEW.entite_type = 'bail' "
             "BEGIN SELECT RAISE(ABORT, 'journal indisponible'); END")
    avant = _etat(bd)
    with pytest.raises(sqlite3.DatabaseError):
        gestion.materialiser_bail_legacy(LOC_A)
    assert _ecrit(avant, _etat(bd)) == {}
    _sql(bd, "DROP TRIGGER t_rel_journal")
    assert gestion.materialiser_bail_legacy(LOC_A)

def test_r2_bail_resilie_seul_rien_a_reconstituer_ni_a_creer(bd, app_test):
    entree, fin = _sql(bd, "SELECT date_entree_bail AS e, date_expiration_bail AS f FROM locataires WHERE id_locataire=?",
                       (LOC_A,))[0].values()
    _sql(bd, "INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_fin, regime_location) "
             "VALUES (?, 1, 'Nouveau', 'Résilié', ?, ?, 'Vide')", (LOC_A, entree, fin))
    assert gestion.get_bail_en_cours(LOC_A) is None
    avant = _etat(bd)
    assert gestion.materialiser_bail_legacy(LOC_A) is None
    assert MARQUE not in _texte(app_test.get(PAGES[0].format(l=LOC_A)))
    assert _ecrit(avant, _etat(bd)) == {}
    assert gestion.get_bail_en_cours(LOC_C)['id_bail']

def test_r3_regime_en_espaces_est_a_renseigner(bd):
    _sql(bd, "UPDATE biens SET regime_location = '   ' WHERE id_bien = ?", (BIEN_SANS,))
    rec = gestion.get_bail_en_cours(LOC_B)
    assert rec['regime_a_renseigner'] is True and rec['regime_location'] == ''
    avant = _etat(bd)
    with pytest.raises(gestion.BailLegacyRefuse):
        gestion.materialiser_bail_legacy(LOC_B)
    assert _ecrit(avant, _etat(bd)) == {}

@pytest.mark.parametrize('url', ['/locataire/{l}/acte-reconduction-tacite/enregistrer', '/locataire/{l}/bail/renouveler'])
def test_r4_refus_bail_a_creer_en_navigation_unifiee(bd, app_test, uploads, url, monkeypatch):
    from routes import baux as baux_module
    monkeypatch.setattr(baux_module, '_valider_dpe_bail', lambda *a, **k: None)
    avant = _etat(bd)
    r = app_test.post(url.format(l=LOC_A), data={'indexation_appliquee': '0', 'date_debut': '2030-01-01'}, headers=NAV)
    assert r.status_code == 422 and r.get_json()['etat'] == 'refus', r.status_code
    from html import unescape
    assert any("rien n'a été écrit" in unescape(m) for m in r.get_json()['messages']), r.get_json()['messages']
    assert _ecrit(avant, _etat(bd)) == {}

def test_c_refus_navigation_unifiee_sans_html_brut(bd, app_test, monkeypatch):
    from routes import baux as baux_module
    monkeypatch.setattr(baux_module, '_valider_dpe_bail', lambda *a, **k: None)
    r = app_test.post(f'/locataire/{LOC_A}/bail/renouveler', data={'date_debut': '2030-01-01'}, headers=NAV)
    assert r.status_code == 422
    assert not any('<a ' in m or '&#39;' in m or '&rarr;' in m for m in r.get_json()['messages']), r.get_json()['messages']

def test_r5_journal_du_geste_manuel_et_complet(bd, app_test):
    app_test.post(f'/locataire/{LOC_A}/bail/creer-depuis-fiche', data={'retour': 'echeance'})
    bail = _sql(bd, "SELECT id_bail FROM baux WHERE id_locataire = ?", (LOC_A,))[0]
    j = _sql(bd, "SELECT * FROM journal_audit WHERE entite_type = 'bail' AND entite_id = ?", (str(bail['id_bail']),))
    assert len(j) == 1 and j[0]['est_automatique'] == 0
    assert 'régime Vide' in j[0]['detail_apres']
    entree, fin = _sql(bd, "SELECT date_entree_bail AS e, date_expiration_bail AS f FROM locataires WHERE id_locataire=?",
                       (LOC_A,))[0].values()
    assert f'du {entree} au {fin}' in j[0]['detail_apres']

def test_r6_creation_statut_vide_refuse_fonction():
    assert statut_a_ecrire('', None)[0] is None and statut_a_ecrire('', None)[1]
    assert statut_a_ecrire(None, None) == ('A régulariser', None)
    assert statut_a_ecrire('', {'statut': None}) == (None, None)

def test_r7_formulaire_de_creation_sans_option_hors_liste(reg, app_test):
    _sql(reg, "DELETE FROM regularisation_lignes")
    _sql(reg, "DELETE FROM regularisations_charges")
    html = app_test.get(f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE}").get_data(as_text=True)
    assert 'valeur actuelle hors liste' not in html
    html = app_test.get("/regularisation/ajouter").get_data(as_text=True)
    assert 'valeur actuelle hors liste' not in html

def _docx(contenu):
    from docx import Document
    return '\n'.join(p.text for p in Document(io.BytesIO(contenu)).paragraphs)

@pytest.mark.parametrize('loc', [LOC_B, LOC_N])
def test_c_courrier_bien_sans_regime_n_invente_pas_vide(bd, app_test, loc):
    fin = date.fromisoformat(_sql(bd, "SELECT date_expiration_bail AS f FROM locataires WHERE id_locataire=?",
                                  (loc,))[0]['f'])
    fin_inventee = (fin + timedelta(days=1)).replace(year=fin.year + 3).strftime('%d/%m/%Y')
    r = app_test.post(f'/locataire/{loc}/acte-reconduction-tacite/telecharger', data={'indexation_appliquee': '0'})
    if r.content_type.startswith('application/vnd'):
        texte = _docx(r.get_data())
        assert fin_inventee not in texte and "Conformément à l'article 10" not in texte, 'durée et article de la location vide'
    apercu = _texte(app_test.get(f'/locataire/{loc}/acte-reconduction-tacite'))
    assert '3 ans' not in apercu, "l'aperçu annonce 3 ans (location vide) pour un régime inconnu"

def test_c_guide_statut_forge_le_resume_ne_dit_pas_montant_inexploitable(reg, app_test):
    c = sqlite3.connect(reg)
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, "
              "solde_report, charges_actuelles) VALUES ('LOC-REL-2', 'Second Temoin', ?, ?, '', 'Actif', 50000, 5000, "
              "50000, 50000, 0, 5000)", (ID_BIEN, f'{ANNEE}-01-01'))
    for m in range(1, 13):
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
                  "VALUES (?, ?, 'LOC-REL-2', 50000, 5000, 55000, 55000, 'Soldé')", (f'TX-REL2-{m:02d}', f'{ANNEE}-{m:02d}'))
    c.commit()
    c.close()
    _poser_statut(reg, HORS_LISTE)
    html = app_test.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    assert 'name="statut_LOC-REL-2"' in html
    data = {'annee': str(ANNEE), 'id_locataire': [ID_LOCATAIRE, 'LOC-REL-2'],
            f'ca_{ID_LOCATAIRE}': '1200.00', f'cr_{ID_LOCATAIRE}': '300.00', f'id_reg_{ID_LOCATAIRE}': f'REG-{ANNEE}-{ID_LOCATAIRE}',
            f'statut_{ID_LOCATAIRE}': 'Zzz', f'notes_{ID_LOCATAIRE}': '',
            'ca_LOC-REL-2': '600.00', 'cr_LOC-REL-2': '500.00', 'statut_LOC-REL-2': 'A régulariser', 'notes_LOC-REL-2': ''}
    r = app_test.post('/regularisation/guide', data=data, follow_redirects=True)
    t = _texte(r)
    assert 'Statut non proposé pour' in t, t[:3000]
    assert _sql(reg, "SELECT statut FROM regularisations_charges WHERE id_locataire = 'LOC-REL-2'"), 'la ligne valide est écrite'
    assert 'montant inexploitable' not in t, 'cause fausse : le statut, pas le montant'
