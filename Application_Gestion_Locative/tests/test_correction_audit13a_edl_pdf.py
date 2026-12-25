# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

import database
import pdf_service
from db import core as db_core

@pytest.fixture
def edl_seede(db_test):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO societes (id_societe, nom_societe, representant_legal) "
        "VALUES ('SOC-EDL', 'SCI Test EDL', 'Jean Bailleur')"
    )
    db_core.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base) "
        "VALUES ('BIEN-EDL', 'SOC-EDL', '5 rue des Lilas, 99100 Villefictive', 45, 70000)"
    )
    db_core.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire) "
        "VALUES ('LOC-EDL', 'Marie Locataire', 'BIEN-EDL', 'Actif')"
    )
    id_edl = database.creer_etat_lieux('LOC-EDL', 'BIEN-EDL', 'Entree',
                                       '2026-06-01', realise_par='Jean Bailleur')
    db_core.execute(
        "UPDATE etats_lieux SET releve_compteur_eau='1234', "
        "observations_generales='RAS générales' WHERE id_edl=?", (id_edl,))
    return id_edl

@pytest.fixture
def pdf_stub(monkeypatch):
    """Documentation retirée de la version publique."""
    capture = {}

    def fake_html_vers_pdf(html):
        capture['html'] = html
        return b"%PDF-1.4 stub 13a"

    monkeypatch.setattr(pdf_service, 'html_vers_pdf', fake_html_vers_pdf)
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'stub')
    return capture

def test_edl_pdf_brouillon_contenu_structure(app_test, edl_seede, pdf_stub):
    resp = app_test.get(f'/edl/{edl_seede}/pdf')
    assert resp.status_code == 200
    assert resp.mimetype == 'application/pdf'
    assert resp.data.startswith(b"%PDF")
    html = pdf_stub['html']
    assert 'État des lieux' in html and 'entrée' in html
    assert 'Brouillon — état des lieux non validé' in html

    assert 'Cuisine' in html or 'Séjour' in html
    assert 'Non renseigné' in html

    assert '1234' in html
    assert 'RAS générales' in html
    assert 'Marie Locataire' in html
    assert 'SCI Test EDL' in html
    assert '5 rue des Lilas' in html
    assert 'loi n°89-462' in html and '2016-382' in html

def test_edl_pdf_valide_sans_bandeau_brouillon(app_test, edl_seede, pdf_stub):
    db_core.execute("UPDATE etats_lieux SET statut='Validé' WHERE id_edl=?", (edl_seede,))
    resp = app_test.get(f'/edl/{edl_seede}/pdf')
    assert resp.status_code == 200
    assert 'Brouillon — état des lieux non validé' not in pdf_stub['html']
    assert 'Validé' in pdf_stub['html']

def test_edl_pdf_inexistant_404(app_test, pdf_stub):
    resp = app_test.get('/edl/99999/pdf')
    assert resp.status_code == 404
