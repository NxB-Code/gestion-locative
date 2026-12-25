"""Documentation retirée de la version publique."""
import uuid
import sqlite3

from helpers import euros_to_cents

class TestEurosToCentsFormatsFrancaisEtAmericains:
    """Documentation retirée de la version publique."""

    def test_espace_normale_milliers(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('1 234,56') == 123456

    def test_espace_insecable_u00a0_milliers(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('1 234,56') == 123456

    def test_espace_fine_insecable_u202f_milliers(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('1 234,56') == 123456

    def test_virgule_seule_decimale_francaise(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('1234,56') == 123456

    def test_format_us_virgule_milliers_point_decimal(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('12,345.67') == 1234567

    def test_format_fr_point_milliers_virgule_decimale(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('1.234,56') == 123456

    def test_point_seul_comportement_historique_inchange(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('12.50') == 1250
        assert euros_to_cents('12.') == 1200

    def test_cas_de_bord_virgule_sans_partie_entiere(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(',5') == 50

    def test_montant_negatif_virgule_francaise(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('-1234,56') == -123456

    def test_montant_negatif_avec_espace_insecable(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents('-1 234,56') == -123456

    def test_contrat_erreur_inchange(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(None) == 0
        assert euros_to_cents('') == 0
        assert euros_to_cents('abc') == 0
        assert euros_to_cents('inf') == 0
        assert euros_to_cents(float('inf')) == 0
        assert euros_to_cents(float('nan')) == 0

    def test_valeurs_non_textuelles_inchangees(self):
        """Documentation retirée de la version publique."""
        assert euros_to_cents(700.00) == 70000
        assert euros_to_cents(0) == 0
        assert euros_to_cents(-150.00) == -15000

def _post_indice_irl(app_test, **data):
    payload = {'trimestre': 'T1', 'annee': '2026', 'valeur': '', 'variation': ''}
    payload.update(data)
    return app_test.post('/indices-irl', data=payload, follow_redirects=True)

def _valeur_indice_irl(db_test, cle):
    conn = sqlite3.connect(db_test)
    row = conn.execute("SELECT valeur FROM indices_irl WHERE cle=?", (cle,)).fetchone()
    conn.close()
    return row[0] if row else None

class TestIndicesIRLValidationEtAntiEcrasement:
    """Documentation retirée de la version publique."""

    def test_valeur_zero_rejetee_rien_ecrit(self, app_test, db_test):
        resp = _post_indice_irl(app_test, valeur='0', trimestre='T1', annee='2026')
        assert _valeur_indice_irl(db_test, 'IRL-T1-2026') is None
        assert 'strictement positive' in resp.get_data(as_text=True)

    def test_valeur_negative_rejetee_rien_ecrit(self, app_test, db_test):
        resp = _post_indice_irl(app_test, valeur='-5', trimestre='T2', annee='2026')
        assert _valeur_indice_irl(db_test, 'IRL-T2-2026') is None
        assert 'strictement positive' in resp.get_data(as_text=True)

    def test_valeur_non_numerique_rejetee_rien_ecrit(self, app_test, db_test):
        resp = _post_indice_irl(app_test, valeur='abc', trimestre='T3', annee='2026')
        assert _valeur_indice_irl(db_test, 'IRL-T3-2026') is None

        assert 'pas un nombre valide' in resp.get_data(as_text=True)

    def test_valeur_500_exact_pas_de_seuil_franchi(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        resp = _post_indice_irl(app_test, valeur='500', trimestre='T4', annee='2026')
        assert _valeur_indice_irl(db_test, 'IRL-T4-2026') == 500.0
        assert 'inhabituelle' not in resp.get_data(as_text=True)

    def test_valeur_superieure_500_ecrite_avec_avertissement_plausibilite(self, app_test, db_test):
        resp = _post_indice_irl(app_test, valeur='600', trimestre='T1', annee='2028')

        assert _valeur_indice_irl(db_test, 'IRL-T1-2028') == 600.0
        assert 'inhabituelle' in resp.get_data(as_text=True)

    def test_doublon_valeur_differente_sans_remplacer_bloque_nominatif(self, app_test, db_test):
        _post_indice_irl(app_test, valeur='145.00', trimestre='T2', annee='2028')
        resp = _post_indice_irl(app_test, valeur='150.00', trimestre='T2', annee='2028')

        assert _valeur_indice_irl(db_test, 'IRL-T2-2028') == 145.0
        page = resp.get_data(as_text=True)
        assert '145.00' in page
        assert '150.00' in page
        assert 'Remplacer' in page

    def test_doublon_valeur_differente_avec_remplacer_ecrit_nominatif(self, app_test, db_test):
        _post_indice_irl(app_test, valeur='145.00', trimestre='T3', annee='2028')
        resp = _post_indice_irl(
            app_test, valeur='150.00', trimestre='T3', annee='2028', remplacer='1'
        )
        assert _valeur_indice_irl(db_test, 'IRL-T3-2028') == 150.0
        page = resp.get_data(as_text=True)
        assert 'remplacé' in page
        assert '145.00' in page
        assert '150.00' in page

    def test_doublon_meme_valeur_no_op_flash_info(self, app_test, db_test):
        _post_indice_irl(app_test, valeur='145.00', trimestre='T4', annee='2028')
        resp = _post_indice_irl(app_test, valeur='145.00', trimestre='T4', annee='2028')
        assert _valeur_indice_irl(db_test, 'IRL-T4-2028') == 145.0
        assert 'déjà enregistré' in resp.get_data(as_text=True)

def _seed_bien_locataire_revision(db_test, *, id_bien, id_loc, loyer_indexe=70000):
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) "
        "VALUES ('soc_qaf6a_rev', 'SCI QA-F6a Révision')"
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, regime_location, zone_tendue,
             surface_m2, archive)
        VALUES (?, 'soc_qaf6a_rev', '1 rue QA-F6a Revision, 75000 Paris', 'Vide', 0,
                40.0, 0)
        """,
        (id_bien,),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, statut_locataire, loyer_hc_bail, loyer_hc_indexe)
        VALUES (?, 'Locataire QA-F6a Révision', ?, '2024-01-01', 'Actif', ?, ?)
        """,
        (id_loc, id_bien, loyer_indexe, loyer_indexe),
    )
    conn.commit()
    conn.close()

def _historique_revisions(db_test, id_loc):
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT indice, ancien_loyer, nouveau_loyer, date_revision "
        "FROM historique_revisions WHERE id_locataire=?",
        (id_loc,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

class TestRevisionManuelleTraceeDansHistorique:
    """Documentation retirée de la version publique."""

    def test_revision_manuelle_cree_une_ligne_historique_marquee_manuel(self, app_test, db_test):
        _seed_bien_locataire_revision(
            db_test, id_bien='bien_qaf6a_rev1', id_loc='loc_qaf6a_rev1', loyer_indexe=70000
        )

        resp = app_test.post(
            '/revision/manuelle',
            data={'soumission_revision': uuid.uuid4().hex, 
                'id_locataire': 'loc_qaf6a_rev1',
                'nouveau_loyer': '750.00',
                'date_revision': '2026-06-15',
            },
            follow_redirects=False,
        )
        assert resp.status_code == 302

        lignes = _historique_revisions(db_test, 'loc_qaf6a_rev1')
        assert len(lignes) == 1
        assert lignes[0]['indice'] == 'MANUEL'
        assert lignes[0]['ancien_loyer'] == 70000
        assert lignes[0]['nouveau_loyer'] == 75000
        assert lignes[0]['date_revision'] == '2026-06-15'

        conn = sqlite3.connect(db_test)
        loyer_bdd = conn.execute(
            "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire=?",
            ('loc_qaf6a_rev1',),
        ).fetchone()[0]
        conn.close()
        assert loyer_bdd == 75000

    def test_revision_manuelle_refusee_ne_cree_pas_de_ligne_historique(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_bien_locataire_revision(
            db_test, id_bien='bien_qaf6a_rev2', id_loc='loc_qaf6a_rev2', loyer_indexe=70000
        )

        resp = app_test.post(
            '/revision/manuelle',
            data={'soumission_revision': uuid.uuid4().hex, 
                'id_locataire': 'loc_qaf6a_rev2',
                'nouveau_loyer': '0',
                'date_revision': '2026-06-15',
            },
            follow_redirects=False,
        )
        assert resp.status_code == 200
        assert _historique_revisions(db_test, 'loc_qaf6a_rev2') == []

def _seed_flux(db_test, *, id_transaction, total_appele, total_encaisse_reel,
               statut, id_loc):
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) "
        "VALUES ('soc_qaf6a_flux', 'SCI QA-F6a Flux')"
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
        VALUES ('bien_qaf6a_flux', 'soc_qaf6a_flux', '2 rue QA-F6a Flux, 75000 Paris', 40.0, 0)
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, statut_locataire, loyer_hc_bail)
        VALUES (?, 'Locataire Flux QA-F6a', 'bien_qaf6a_flux', '2024-01-01', 'Actif', 70000)
        """,
        (id_loc,),
    )
    conn.execute(
        """
        INSERT INTO flux_financiers
            (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
             charges_appelees, total_appele, total_encaisse_reel, statut_paiement,
             rapproche)
        VALUES (?, '2026-06', ?, ?, 0, ?, ?, ?, 0)
        """,
        (id_transaction, id_loc, total_appele, total_appele, total_encaisse_reel, statut),
    )
    conn.commit()
    conn.close()

def _flux_row(db_test, id_transaction):
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT statut_paiement, total_encaisse_reel, solde_comptable "
        "FROM flux_financiers WHERE id_transaction=?",
        (id_transaction,),
    ).fetchone()
    conn.close()
    return dict(row)

class TestFluxMarquerPayeGereEncaisseReel:
    """Documentation retirée de la version publique."""

    def test_encaisse_reel_nul_porte_au_montant_appele(self, app_test, db_test):
        _seed_flux(
            db_test, id_transaction='FLX-QAF6A-1', total_appele=80000,
            total_encaisse_reel=0, statut='Impayé', id_loc='loc_qaf6a_flux1',
        )
        resp = app_test.post('/flux/FLX-QAF6A-1/marquer_paye', follow_redirects=True)

        row = _flux_row(db_test, 'FLX-QAF6A-1')
        assert row['statut_paiement'] == 'Soldé'
        assert row['total_encaisse_reel'] == 80000
        assert row['solde_comptable'] == 0
        assert '800.00' in resp.get_data(as_text=True)

    def test_encaisse_reel_partiel_conserve_sans_ecrasement(self, app_test, db_test):
        _seed_flux(
            db_test, id_transaction='FLX-QAF6A-2', total_appele=80000,
            total_encaisse_reel=50000, statut='Partiel', id_loc='loc_qaf6a_flux2',
        )
        resp = app_test.post('/flux/FLX-QAF6A-2/marquer_paye', follow_redirects=True)

        row = _flux_row(db_test, 'FLX-QAF6A-2')

        assert row['statut_paiement'] == 'Partiel'

        assert row['total_encaisse_reel'] == 50000

        page = resp.get_data(as_text=True)
        assert '500.00' in page
        assert '300.00' in page
        assert 'indiquez la date' in page and 'Détail paiements' in page

    def test_encaisse_reel_deja_couvrant_comportement_inchange(self, app_test, db_test):
        _seed_flux(
            db_test, id_transaction='FLX-QAF6A-3', total_appele=80000,
            total_encaisse_reel=80000, statut='Partiel', id_loc='loc_qaf6a_flux3',
        )
        resp = app_test.post('/flux/FLX-QAF6A-3/marquer_paye', follow_redirects=True)

        row = _flux_row(db_test, 'FLX-QAF6A-3')

        assert row['statut_paiement'] == 'Partiel'
        assert row['total_encaisse_reel'] == 80000
        assert 'déjà couvert par les paiements imputés' in resp.get_data(as_text=True)

class TestFlashRevisionManuelleEnEuros:
    """Documentation retirée de la version publique."""

    def test_flash_confirme_en_euros_pas_en_centimes(self, app_test, db_test):
        _seed_bien_locataire_revision(
            db_test, id_bien='bien_qaf6a_rev3', id_loc='loc_qaf6a_rev3',
            loyer_indexe=70000,
        )
        resp = app_test.post(
            '/revision/manuelle',
            data={'soumission_revision': uuid.uuid4().hex, 
                'id_locataire': 'loc_qaf6a_rev3',
                'nouveau_loyer': '750.00',
                'date_revision': '2026-06-15',
            },
            follow_redirects=False,
        )
        assert resp.status_code == 302

        with app_test.session_transaction() as sess:
            flashes = [message for _cat, message in sess.get('_flashes', [])]
        texte = ' | '.join(flashes)
        assert '750.00 €' in texte
        assert '75000.00' not in texte

def _flux_row_complet(db_test, id_transaction):
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT statut_paiement, total_encaisse_reel, solde_comptable, "
        "date_encaissement FROM flux_financiers WHERE id_transaction=?",
        (id_transaction,),
    ).fetchone()
    conn.close()
    return dict(row)

class TestMarquerPayeAnnulable:
    """Documentation retirée de la version publique."""

    def test_second_clic_annule_le_marquage_du_jour(self, app_test, db_test):
        _seed_flux(db_test, id_transaction='FLX-QAF6A-R01', total_appele=80000,
                   total_encaisse_reel=0, statut='Impayé', id_loc='loc_qaf6a_r01')

        r1 = app_test.post('/flux/FLX-QAF6A-R01/marquer_paye',
                           follow_redirects=False)
        assert r1.status_code == 302
        apres_clic1 = _flux_row_complet(db_test, 'FLX-QAF6A-R01')
        assert apres_clic1['statut_paiement'] == 'Soldé'
        assert apres_clic1['total_encaisse_reel'] == 80000

        r2 = app_test.post('/flux/FLX-QAF6A-R01/marquer_paye', data={'geste': 'annuler'},
                           follow_redirects=False)
        assert r2.status_code == 302
        apres_clic2 = _flux_row_complet(db_test, 'FLX-QAF6A-R01')
        assert apres_clic2['total_encaisse_reel'] == 0
        assert apres_clic2['statut_paiement'] == 'Impayé'
        assert apres_clic2['date_encaissement'] is None

    def test_toggle_ne_detruit_jamais_un_encaissement_reel(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        _seed_flux(db_test, id_transaction='FLX-QAF6A-R01B', total_appele=80000,
                   total_encaisse_reel=80000, statut='Soldé',
                   id_loc='loc_qaf6a_r01b')

        r = app_test.post('/flux/FLX-QAF6A-R01B/marquer_paye',
                          follow_redirects=False)
        assert r.status_code == 302
        row = _flux_row_complet(db_test, 'FLX-QAF6A-R01B')
        assert row['total_encaisse_reel'] == 80000
        assert row['statut_paiement'] == 'Soldé'

class TestRevisionManuelleCorrectionMemeJour:
    """Documentation retirée de la version publique."""

    def test_correction_meme_jour_passe(self, app_test, db_test):
        _seed_bien_locataire_revision(
            db_test, id_bien='bien_qaf6a_r02', id_loc='loc_qaf6a_r02',
            loyer_indexe=70000,
        )
        r1 = app_test.post('/revision/manuelle', data={'soumission_revision': uuid.uuid4().hex, 
            'id_locataire': 'loc_qaf6a_r02', 'nouveau_loyer': '750.00',
            'date_revision': '2026-06-15'}, follow_redirects=False)
        assert r1.status_code == 302

        r2 = app_test.post('/revision/manuelle', data={'soumission_revision': uuid.uuid4().hex, 
            'id_locataire': 'loc_qaf6a_r02', 'nouveau_loyer': '760.00',
            'date_revision': '2026-06-15'}, follow_redirects=False)
        assert r2.status_code == 302

        conn = sqlite3.connect(db_test)
        loyer = conn.execute(
            "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire=?",
            ('loc_qaf6a_r02',)).fetchone()[0]
        nb_manuel = conn.execute(
            "SELECT COUNT(*) FROM historique_revisions "
            "WHERE id_locataire=? AND indice='MANUEL'",
            ('loc_qaf6a_r02',)).fetchone()[0]
        conn.close()
        assert loyer == 76000
        assert nb_manuel == 2

    def test_date_strictement_anterieure_bloquee_proprement(self, app_test,
                                                            db_test, caplog):
        import logging as _logging
        _seed_bien_locataire_revision(
            db_test, id_bien='bien_qaf6a_r02b', id_loc='loc_qaf6a_r02b',
            loyer_indexe=70000,
        )
        r1 = app_test.post('/revision/manuelle', data={'soumission_revision': uuid.uuid4().hex, 
            'id_locataire': 'loc_qaf6a_r02b', 'nouveau_loyer': '750.00',
            'date_revision': '2026-06-15'}, follow_redirects=False)
        assert r1.status_code == 302

        with caplog.at_level(_logging.CRITICAL):
            r2 = app_test.post('/revision/manuelle', data={'soumission_revision': uuid.uuid4().hex, 
                'id_locataire': 'loc_qaf6a_r02b', 'nouveau_loyer': '760.00',
                'date_revision': '2026-06-10'}, follow_redirects=False)

        assert r2.status_code == 302
        assert not any(rec.levelno >= _logging.CRITICAL
                       for rec in caplog.records)

        conn = sqlite3.connect(db_test)
        loyer = conn.execute(
            "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire=?",
            ('loc_qaf6a_r02b',)).fetchone()[0]
        conn.close()
        assert loyer == 75000

        with app_test.session_transaction() as sess:
            flashes = ' | '.join(m for _c, m in sess.get('_flashes', []))
        assert 'antérieure' in flashes
        assert 'inattendue' not in flashes
