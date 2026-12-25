"""Documentation retirée de la version publique."""
import io
import sqlite3
import zipfile
from contextlib import closing

import pytest

SECRET = 'NOTE-SECRETE'
IDENT, IDENTITE, MOIS = 'loc_note', 'Fictif note', '2026-03'
TABLES = ('locataires', 'baux', 'biens', 'regularisations_charges', 'restitutions_dg')
SEMIS = [
    "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_note', 'SCI NOTE', 0)",
    "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, statut_bien,"
    " archive, gestion_deleguee, zone_tendue) VALUES ('bien_note', 'soc_note', 'Adresse fictive A', 'Appartement', 'Vide',"
    " 40.0, 'Occupe', 0, 0, 0)",
    "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, date_expiration_bail,"
    " statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, archive, renouvellement_tacite) VALUES ('loc_note',"
    " 'bien_note', 'Fictif note', '2025-01-01', '2027-12-31', 'Actif', 70000, 5000, 70000, 0, 1)",
    "INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_fin, loyer_hc_bail, charges_bail,"
    " date_signature) VALUES ('loc_note', 1, 'Initial', 'Signé', '2025-01-01', '2027-12-31', 70000, 5000, '2024-12-20')",
    "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
    " total_appele, total_encaisse_reel, date_encaissement, statut_paiement, type_document, numero_quittance, archive)"
    " VALUES ('Q-note', '2026-03', 'loc_note', 70000, 5000, 75000, 75000, '2026-03-05', 'Soldé', 'Quittance', 'Q-note', 0)",
    "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut,"
    " date_reg) VALUES ('REG-note', 2025, 'loc_note', 60000, 66000, 6000, 'A régulariser', '2026-03-01')",
    "INSERT INTO regularisation_lignes (id_reg, ordre, poste, recuperable, montant_total_syndic, quote_part_locataire)"
    " VALUES ('REG-note', 1, 'Eau froide', 1, 66000, 66000)",
    "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_remise_cles, date_restitution, depot_initial,"
    " montant_restitue, statut) VALUES ('RDG-note', 'loc_note', '2026-03-31', '2026-03-31', 70000, 70000, 'En cours')",
]

@pytest.fixture
def base_notee(db_test):
    with closing(sqlite3.connect(db_test)) as conn:
        for ordre in SEMIS:
            conn.execute(ordre)
        notees = set()
        for table in TABLES:
            if any(colonne[1] == 'notes' for colonne in conn.execute(f'PRAGMA table_info({table})')):
                conn.execute(f'UPDATE {table} SET notes = ?', (SECRET,))
                notees.add(table)
        conn.commit()
    assert {'locataires', 'baux', 'regularisations_charges', 'restitutions_dg'} <= notees
    return db_test

def _sans_note(texte, attendu=IDENTITE):
    assert attendu in texte, 'ce n’est pas le document attendu'
    assert SECRET not in texte

def test_n2_contrat_word(base_notee):
    from database import get_bail_actif, get_locataire_pour_avis
    from db.core import fetchone
    from routes.baux import _fusionner_locataire_et_bail
    from services.generation_bail import generer_docx_bail
    bien = dict(fetchone("SELECT * FROM biens WHERE id_bien = 'bien_note'"))
    loc = _fusionner_locataire_et_bail(get_locataire_pour_avis(IDENT), get_bail_actif(IDENT))
    assert loc['notes'] == SECRET
    fichier, _nom = generer_docx_bail(loc, bien, IDENT)
    with zipfile.ZipFile(io.BytesIO(fichier.read())) as docx:
        texte = ''.join(docx.read(nom).decode('utf-8', 'ignore') for nom in docx.namelist() if nom.endswith('.xml'))
    _sans_note(texte)

@pytest.mark.parametrize('adresse', [f'/bail/{IDENT}', '/regularisation/REG-note/notice', '/quittances/Q-note',
                                     f'/avis/{IDENT}?mois={MOIS}'],
                         ids=['apercu_du_bail', 'notice', 'quittance_du_mois', 'avis'])
def test_n2_pages_remises(app_test, base_notee, adresse):
    reponse = app_test.get(adresse)
    assert reponse.status_code == 200
    _sans_note(reponse.get_data(as_text=True))

def test_n2_decompte_de_charges(app_test, base_notee, monkeypatch):
    import routes.locatif.regularisations as regularisations
    rendus = []
    reel = regularisations.render_template

    def capter(gabarit, **contexte):
        rendus.append((gabarit, reel(gabarit, **contexte)))
        return rendus[-1][1]

    monkeypatch.setattr(regularisations, 'render_template', capter)
    app_test.get('/regularisation/REG-note/decompte/pdf')
    _sans_note(next(html for gabarit, html in rendus if gabarit == 'regularisation_decompte_locataire_pdf.html'))

def test_n2_bilan_de_sortie_pdf(app_test, base_notee, monkeypatch):
    import helpers
    import pdf_service
    from flask import render_template
    capture = {}

    def faux_pdf(gabarit, contexte, nom, **options):
        capture['rendu'] = render_template(gabarit, **contexte)
        return 'ok'

    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'xhtml2pdf')
    monkeypatch.setattr(helpers, 'generer_pdf_depuis_template', faux_pdf)
    assert app_test.get(f'/locataires/{IDENT}/sortie/bilan/pdf').status_code == 200
    _sans_note(capture['rendu'])
