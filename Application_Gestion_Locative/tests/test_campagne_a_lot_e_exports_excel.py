"""Documentation retirée de la version publique."""
import io
import sqlite3

import pytest

openpyxl = pytest.importorskip('openpyxl')

def _seed_socle(db_path):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC_E', 'SCI Lot E', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, archive)
           VALUES ('BIEN_E', 'SOC_E', '1 rue des Exports', 40.0, 0)""")
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail,
                charges_bail, solde_ouverture)
           VALUES ('LOC_E', 'Locataire Export', 'BIEN_E', '2024-01-01',
                   'Actif', 60000, 10000, 0)""")
    conn.commit()
    conn.close()

def _seed_donnees_export(db_path):
    conn = sqlite3.connect(db_path)

    conn.execute(
        """INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin,
                                description, montant_ht, montant_ttc,
                                statut, deductible)
           VALUES ('TRV_E', 'BIEN_E', '2026-03-01', '2026-03-10',
                   'Peinture', 100000, 120000, 'Terminé', 1)""")

    conn.execute(
        """INSERT INTO sinistres (id_sinistre, id_bien, date_sinistre, nature,
                                  montant_estime, montant_indemnise, statut)
           VALUES ('SIN_E', 'BIEN_E', '2026-02-01', 'Dégât des eaux',
                   250000, 100000, 'Clôturé')""")

    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees,
                charges_reelles, ecart, statut, archive)
           VALUES ('REG_E', 2026, 'LOC_E', 80000, 95000, 15000,
                   'A régulariser', 0)""")
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees,
                charges_reelles, ecart, statut, archive)
           VALUES ('REG_E_ARCH', 2026, 'LOC_E', 99900, 99900, 99900,
                   'A régulariser', 1)""")

    conn.execute(
        """INSERT INTO releve_bancaire (id_ligne, date_operation, libelle,
                                        montant, sens, statut)
           VALUES ('LIG_E', '2026-01-05', 'VIR LOYER', 70000, 'credit',
                   'Non rapproché')""")

    conn.execute(
        """INSERT INTO historique_revisions
               (id_locataire, date_revision, ancien_loyer, nouveau_loyer,
                variation_pct, indice)
           VALUES ('LOC_E', '2026-01-01', 70000, 71400, 2.0, 'IRL')""")

    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, solde_comptable, report_mois_precedent,
                statut_paiement, type_document, rapproche, archive)
           VALUES ('FLX_E', '2026-01', 'LOC_E', 60000, 10000, 70000,
                   70000, 0, 0, 'Soldé', 'Quittance', 0, 0)""")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, solde_comptable, report_mois_precedent,
                statut_paiement, type_document, rapproche, archive)
           VALUES ('FLX_E_ARCH', '2026-02', 'LOC_E', 60000, 10000, 70000,
                   70000, 0, 0, 'Soldé', 'Quittance', 0, 1)""")
    conn.commit()
    conn.close()

def _telecharger_classeur(client, query=''):
    resp = client.get('/export/excel' + query)
    assert resp.status_code == 200, resp.status_code
    return openpyxl.load_workbook(io.BytesIO(resp.data), data_only=True)

def _col(ws, header):
    """Documentation retirée de la version publique."""
    for c in range(1, ws.max_column + 1):
        if ws.cell(1, c).value == header:
            return c
    raise AssertionError(
        f"En-tête {header!r} introuvable dans {ws.title!r} : "
        f"{[ws.cell(1, c).value for c in range(1, ws.max_column + 1)]}")

def _lignes(ws, col_id, valeur):
    """Documentation retirée de la version publique."""
    return [r for r in range(2, ws.max_row + 1)
            if ws.cell(r, col_id).value == valeur]

class TestExportExcelRouteVivante:
    def test_e1_travaux_en_euros(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_donnees_export(db_test)
        wb = _telecharger_classeur(app_test)
        ws = wb['Travaux']
        r = _lignes(ws, _col(ws, 'ID'), 'TRV_E')[0]
        assert ws.cell(r, _col(ws, 'Montant HT (€)')).value == 1000.00
        assert ws.cell(r, _col(ws, 'Montant TTC (€)')).value == 1200.00

    def test_e2_sinistres_en_euros(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_donnees_export(db_test)
        wb = _telecharger_classeur(app_test)
        ws = wb['Sinistres']
        r = _lignes(ws, _col(ws, 'ID'), 'SIN_E')[0]
        assert ws.cell(r, _col(ws, 'Montant estimé (€)')).value == 2500.00
        assert ws.cell(r, _col(ws, 'Montant indemnisé (€)')).value == 1000.00

    def test_e3_regularisations_en_euros_et_archivee_exclue(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_donnees_export(db_test)
        wb = _telecharger_classeur(app_test)
        ws = wb['Régularisations charges']
        cid = _col(ws, 'ID Reg')
        r = _lignes(ws, cid, 'REG_E')[0]
        assert ws.cell(r, _col(ws, 'Charges appelées (€)')).value == 800.00
        assert ws.cell(r, _col(ws, 'Charges réelles (€)')).value == 950.00
        assert ws.cell(r, _col(ws, 'Écart (€)')).value == 150.00
        assert _lignes(ws, cid, 'REG_E_ARCH') == []

    def test_e4_releve_bancaire_en_euros(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_donnees_export(db_test)
        wb = _telecharger_classeur(app_test)
        ws = wb['Relevé bancaire']
        r = _lignes(ws, _col(ws, 'ID Ligne'), 'LIG_E')[0]
        assert ws.cell(r, _col(ws, 'Montant (€)')).value == 700.00

    def test_e5_revisions_en_euros_avec_unite(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_donnees_export(db_test)
        wb = _telecharger_classeur(app_test)
        ws = wb['Révisions']
        r = _lignes(ws, _col(ws, 'Date'), '2026-01-01')[0]
        assert ws.cell(r, _col(ws, 'Ancien loyer (€)')).value == 700.00
        assert ws.cell(r, _col(ws, 'Nouveau loyer (€)')).value == 714.00

    def test_e6_flux_archives_exclus_et_entete_solde(self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_donnees_export(db_test)
        wb = _telecharger_classeur(app_test)
        ws = wb['Flux financiers']
        cid = _col(ws, 'ID Transaction')
        assert len(_lignes(ws, cid, 'FLX_E')) == 1
        assert _lignes(ws, cid, 'FLX_E_ARCH') == []

        _col(ws, 'Solde comptable (chaîné) (€)')

    def test_e7_score_sante_annonce_le_perimetre_selectionne_si_filtre(
            self, db_test, app_test):
        """Documentation retirée de la version publique."""
        _seed_socle(db_test)
        _seed_donnees_export(db_test)

        wb = _telecharger_classeur(app_test)
        assert wb['Score de santé'].cell(1, 1).value == \
            'Score de santé du patrimoine'

        wb2 = _telecharger_classeur(app_test, '?id_societe=SOC_E')
        assert wb2['Score de santé'].cell(1, 1).value == (
            'Score de santé du périmètre sélectionné (situation actuelle)')
