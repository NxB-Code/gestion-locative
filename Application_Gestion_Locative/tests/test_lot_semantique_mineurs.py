"""Documentation retirée de la version publique."""
import sqlite3

from validators import valider_bien

def _seed_bien(db_path, id_bien='BIEN-SEM-MIN'):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('soc_sem_min', 'SCI Sémantique Mineurs', 0)")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, regime_location,
                loyer_hc_base, charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'soc_sem_min', '1 rue des Mineurs', 'Vide',
                   70000, 6000, 42.0, 'Loué', 0)""",
        (id_bien,))
    conn.commit()
    conn.close()
    return id_bien

def _solde_report(db_path, id_loc):
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT solde_report FROM locataires WHERE id_locataire=?",
                       (id_loc,)).fetchone()
    conn.close()
    return row[0] if row else None

def _insert_flux_impaye(db_path, id_loc, mois, loyer):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, solde_comptable, report_mois_precedent,
                statut_paiement, type_document, rapproche, archive)
           VALUES (?, ?, ?, ?, 0, ?, 0, ?, 0, 'En attente', 'Quittance', 0, 0)""",
        (f'FLX-{id_loc}-{mois}', mois, id_loc, loyer, loyer, loyer))
    conn.commit()
    conn.close()

class TestFormulaireLocataireSoldeReportCalcule:
    def test_creation_ignore_le_solde_report_poste(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        id_bien = _seed_bien(db_test)
        resp = app_test.post('/locataires/ajouter', data={
            'id_locataire': 'LOC-SEM-CREA',
            'id_bien_affecte': id_bien,
            'identite_complete': 'Locataire Création',
            'statut_locataire': 'Actif',
            'type_charges': 'Provision',
            'loyer_hc_bail': '700',
            'charges_bail': '60',
            'solde_report': '999',
            'solde_ouverture': '300',
            'nb_mois_dg': '1',
        }, follow_redirects=False)
        assert resp.status_code == 302
        assert _solde_report(db_test, 'LOC-SEM-CREA') == 30000

    def test_modification_n_ecrase_pas_la_valeur_calculee(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        id_bien = _seed_bien(db_test, id_bien='BIEN-SEM-MOD')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, statut_locataire, loyer_hc_bail,
                    charges_bail, solde_ouverture, solde_report, depot_garantie, nb_mois_dg)
               VALUES ('LOC-SEM-MOD', 'Locataire Modif', ?, '2024-01-01',
                       'Actif', 70000, 6000, 0, 0, 70000, 1)""", (id_bien,))
        conn.commit()
        conn.close()
        _insert_flux_impaye(db_test, 'LOC-SEM-MOD', '2026-01', 70000)

        resp = app_test.post('/locataires/LOC-SEM-MOD/modifier', data={
            'id_bien_affecte': id_bien,
            'identite_complete': 'Locataire Modif',
            'statut_locataire': 'Actif',
            'loyer_hc_bail': '700',
            'charges_bail': '60',
            'solde_report': '0',
            'solde_ouverture': '0',
            'nb_mois_dg': '1',
        }, follow_redirects=False)
        assert resp.status_code == 302

        assert _solde_report(db_test, 'LOC-SEM-MOD') == 70000

    def test_modification_solde_ouverture_repercute_sur_solde_report(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        id_bien = _seed_bien(db_test, id_bien='BIEN-SEM-OUV')
        conn = sqlite3.connect(db_test)
        conn.execute(
            """INSERT INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, statut_locataire, loyer_hc_bail,
                    charges_bail, solde_ouverture, solde_report, depot_garantie, nb_mois_dg)
               VALUES ('LOC-SEM-OUV', 'Locataire Ouverture', ?, '2024-01-01',
                       'Actif', 70000, 6000, 0, 0, 70000, 1)""", (id_bien,))
        conn.commit()
        conn.close()

        resp = app_test.post('/locataires/LOC-SEM-OUV/modifier', data={
            'id_bien_affecte': id_bien,
            'identite_complete': 'Locataire Ouverture',
            'statut_locataire': 'Actif',
            'loyer_hc_bail': '700',
            'charges_bail': '60',
            'solde_report': '0',
            'solde_ouverture': '-150',
            'nb_mois_dg': '1',
        }, follow_redirects=False)
        assert resp.status_code == 302
        assert _solde_report(db_test, 'LOC-SEM-OUV') == -15000

class TestValidationRegimeParTypeLot:
    _BASE = {
        'id_bien': 'B-VAL', 'id_societe': 'S-VAL',
        'adresse_complete': '1 rue de la Validation',
    }

    def test_cave_meublee_avertit_sans_bloquer(self, db_test):
        form = dict(self._BASE, type_lot='Cave', regime_location='Meublé')
        res = valider_bien(form, mode='creation')
        averts = [a for a in res['avertissements']
                  if 'Meublé' in a and 'Cave' in a]
        assert len(averts) == 1

    def test_terrain_commercial_avertit(self, db_test):
        form = dict(self._BASE, type_lot='Terrain',
                    regime_location='Commercial 3-6-9')
        res = valider_bien(form, mode='creation')
        assert any('Terrain' in a and 'Commercial 3-6-9' in a
                   for a in res['avertissements'])

    def test_combinaisons_valides_sans_avertissement(self, db_test):
        for type_lot, regime in (
            ('Cave', 'Vide'), ('Cave', 'Précaire'),
            ('Appartement', 'Meublé'),
            ('Local commercial', 'Commercial 3-6-9'),
        ):
            form = dict(self._BASE, type_lot=type_lot, regime_location=regime)
            res = valider_bien(form, mode='creation')
            assert not [a for a in res['avertissements']
                        if 'régime de location' in a and 'prévu' in a], \
                f"faux positif pour {type_lot}/{regime}"

    def test_type_inconnu_ou_regime_vide_non_contraints(self, db_test):
        for type_lot, regime in (('Immeuble', 'Meublé'), ('Cave', '')):
            form = dict(self._BASE, type_lot=type_lot, regime_location=regime)
            res = valider_bien(form, mode='creation')
            assert not [a for a in res['avertissements']
                        if 'régime de location' in a and 'prévu' in a]

class TestFluxModifierGardeDoublon:
    def _seed_deux_flux(self, db_path):
        _seed_bien(db_path, id_bien='BIEN-SEM-DBL')
        conn = sqlite3.connect(db_path)
        conn.execute(
            """INSERT INTO locataires
                   (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, statut_locataire, loyer_hc_bail,
                    charges_bail, solde_ouverture, solde_report)
               VALUES ('LOC-SEM-DBL', 'Locataire Doublon', 'BIEN-SEM-DBL',
                       '2024-01-01', 'Actif', 70000, 0, 0, 0)""")
        conn.commit()
        conn.close()
        _insert_flux_impaye(db_path, 'LOC-SEM-DBL', '2026-01', 70000)
        _insert_flux_impaye(db_path, 'LOC-SEM-DBL', '2026-02', 70000)

    def test_deplacement_vers_mois_occupe_refuse(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        self._seed_deux_flux(db_test)
        resp = app_test.post('/flux/FLX-LOC-SEM-DBL-2026-02/modifier', data={
            'id_locataire': 'LOC-SEM-DBL',
            'mois_facturation': '2026-01',
            'loyer_hc_appele': '700', 'charges_appelees': '0',
            'total_encaisse_reel': '0', 'date_encaissement': '',
            'type_document': 'Quittance', 'notes_paiement': '',
        }, follow_redirects=True)
        assert resp.status_code == 200
        body = resp.get_data(as_text=True)
        assert 'existe déjà' in body
        conn = sqlite3.connect(db_test)
        mois = conn.execute(
            "SELECT mois_facturation FROM flux_financiers "
            "WHERE id_transaction='FLX-LOC-SEM-DBL-2026-02'").fetchone()[0]
        conn.close()
        assert mois == '2026-02'

    def test_edition_sans_changement_de_position_passe(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        self._seed_deux_flux(db_test)
        resp = app_test.post('/flux/FLX-LOC-SEM-DBL-2026-02/modifier', data={
            'id_locataire': 'LOC-SEM-DBL',
            'mois_facturation': '2026-02',
            'loyer_hc_appele': '700', 'charges_appelees': '0',
            'total_encaisse_reel': '700', 'date_encaissement': '2026-02-05',
            'type_document': 'Quittance', 'notes_paiement': '',
        }, follow_redirects=False)
        assert resp.status_code == 302
        conn = sqlite3.connect(db_test)
        enc = conn.execute(
            "SELECT total_encaisse_reel FROM flux_financiers "
            "WHERE id_transaction='FLX-LOC-SEM-DBL-2026-02'").fetchone()[0]
        conn.close()
        assert enc == 70000

class TestModeleEmailAvisEnrichi:
    def test_rendu_avec_arriere_et_deja_regle(self, db_test):
        """Documentation retirée de la version publique."""
        from db.documents import rendre_template_email
        rendu = rendre_template_email('avis_echeance', {
            'civilite': 'Monsieur', 'nom': 'Test', 'mois_label': 'Février 2026',
            'adresse': '1 rue T', 'loyer_hc': '1000.00', 'charges': '0.00',
            'report': '1000.00', 'report_type': 'arriere',
            'report_libelle': 'Arriéré ajouté', 'deja_regle': '500.00',
            'total': '1500.00', 'date_limite': '01/03/2026',
            'nom_societe': 'SCI T',
        })
        assert rendu is not None
        assert 'Arriéré ajouté : +1000.00 €' in rendu['corps']
        assert 'Déjà réglé : -500.00 €' in rendu['corps']
        assert 'Total à régler : 1500.00 €' in rendu['corps']

    def test_rendu_nominal_sans_lignes_conditionnelles(self, db_test):
        """Documentation retirée de la version publique."""
        from db.documents import rendre_template_email
        rendu = rendre_template_email('avis_echeance', {
            'civilite': 'Madame', 'nom': 'Test', 'mois_label': 'Mars 2026',
            'adresse': '1 rue T', 'loyer_hc': '700.00', 'charges': '60.00',
            'report': '0.00', 'report_type': 'none',
            'report_libelle': 'Aucun report', 'deja_regle': '0.00',
            'total': '760.00', 'date_limite': '01/04/2026',
            'nom_societe': 'SCI T',
        })
        assert 'Arriéré' not in rendu['corps']
        assert 'Déjà réglé' not in rendu['corps']
        assert 'Total à régler : 760.00 €' in rendu['corps']

    def test_mise_a_niveau_defensive_du_modele_legacy_non_personnalise(self, db_test):
        """Documentation retirée de la version publique."""
        from db.documents import (_CORPS_AVIS_ECHEANCE_V1,
                                  initialiser_modeles_email_defaut)
        conn = sqlite3.connect(db_test)
        conn.execute("UPDATE modeles_email SET corps=? WHERE id_modele='avis_echeance'",
                     (_CORPS_AVIS_ECHEANCE_V1,))
        conn.commit()
        conn.close()
        initialiser_modeles_email_defaut()
        conn = sqlite3.connect(db_test)
        corps = conn.execute("SELECT corps FROM modeles_email "
                             "WHERE id_modele='avis_echeance'").fetchone()[0]
        conn.close()
        assert 'deja_regle' in corps

        conn = sqlite3.connect(db_test)
        conn.execute("UPDATE modeles_email SET corps='PERSONNALISÉ' "
                     "WHERE id_modele='avis_echeance'")
        conn.commit()
        conn.close()
        initialiser_modeles_email_defaut()
        conn = sqlite3.connect(db_test)
        corps = conn.execute("SELECT corps FROM modeles_email "
                             "WHERE id_modele='avis_echeance'").fetchone()[0]
        conn.close()
        assert corps == 'PERSONNALISÉ'
