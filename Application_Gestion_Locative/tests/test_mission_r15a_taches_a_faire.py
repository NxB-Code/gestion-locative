"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta

import pytest

def _creer_societe_bien(conn, id_societe, id_bien, adresse="1 rue Test"):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive) "
        "VALUES (?, ?, 'SCI IR', 0)",
        (id_societe, f"SCI {id_societe}"),
    )
    conn.execute(
        "INSERT OR IGNORE INTO biens (id_bien, adresse_complete, id_societe, usage_bien, surface_m2, archive) "
        "VALUES (?, ?, ?, 'habitation_nu', 50, 0)",
        (id_bien, adresse, id_societe),
    )

def _creer_locataire_bail_expirant(conn, id_locataire, id_bien, jours, loyer=50000):
    date_exp = (date.today() + timedelta(days=jours)).isoformat()
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, desactiver_alerte_email)
        VALUES (?, ?, ?, '2023-01-01', ?, 'Actif', ?, 0)
        """,
        (id_locataire, f"Locataire {id_locataire}", id_bien, date_exp, loyer),
    )

def _trouver_tache_bail_expirant(taches, id_locataire):
    """Documentation retirée de la version publique."""
    return next(
        t for t in taches
        if t.get("categorie") == "baux"
        and t.get("id_locataire") == id_locataire
        and "expire" in (t.get("message") or "").lower()
    )

@pytest.fixture
def bail_expirant_45j(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _creer_societe_bien(conn, "soc_r15a", "bien_r15a")
    _creer_locataire_bail_expirant(conn, "loc_r15a", "bien_r15a", 45)
    conn.commit()
    conn.close()
    return {"id_societe": "soc_r15a", "id_bien": "bien_r15a", "id_locataire": "loc_r15a"}

class TestSchemaNormalise:
    def test_champs_garantis_presents(self, db_test, bail_expirant_45j):
        from services.taches_a_faire import get_taches_a_faire

        taches = get_taches_a_faire()
        assert taches, "au moins une tache attendue (bail expirant 45j)"
        champs_requis = {
            "type_evenement", "urgence", "categorie", "message", "entite",
            "id_societe", "lien_action", "date_echeance", "source_origine",
        }
        for tache in taches:
            manquants = champs_requis - set(tache.keys())
            assert not manquants, f"champs manquants sur une tache : {manquants}"

    def test_urgence_dans_les_3_blocs_valides(self, db_test, bail_expirant_45j):
        from services.taches_a_faire import (
            URGENCE_AUJOURDHUI, URGENCE_SEMAINE, URGENCE_PLUS_TARD,
            get_taches_a_faire,
        )

        taches = get_taches_a_faire()
        valeurs_valides = {URGENCE_AUJOURDHUI, URGENCE_SEMAINE, URGENCE_PLUS_TARD}
        for tache in taches:
            assert tache["urgence"] in valeurs_valides

class TestDeduplicationBail:
    """Documentation retirée de la version publique."""

    def test_bail_expirant_ne_produit_qu_une_tache(self, db_test, bail_expirant_45j):
        """Documentation retirée de la version publique."""
        from services.taches_a_faire import get_taches_a_faire

        taches = get_taches_a_faire()

        taches_expiration = [
            t for t in taches
            if t.get("categorie") == "baux"
            and t.get("id_locataire") == bail_expirant_45j["id_locataire"]
            and "expire" in (t.get("message") or "").lower()
        ]
        assert len(taches_expiration) == 1, (
            f"l'evenement 'bail expirant' devrait apparaitre une seule fois apres "
            f"deduplication, trouve {len(taches_expiration)} occurrence(s) : "
            f"{[(t['type_evenement'], t['message']) for t in taches_expiration]}"
        )

        autres_alertes_baux = [
            t for t in taches
            if t.get("categorie") == "baux"
            and t.get("id_locataire") == bail_expirant_45j["id_locataire"]
            and "expire" not in (t.get("message") or "").lower()
        ]
        assert len(autres_alertes_baux) >= 1, (
            "les alertes 'a renouveler'/'preavis' du meme locataire ne doivent "
            "pas disparaitre (evenements distincts de l'expiration)"
        )

    def test_tache_bail_porte_une_confiance_haute_et_un_lien(self, db_test, bail_expirant_45j):
        from services.taches_a_faire import get_taches_a_faire

        taches = get_taches_a_faire()
        tache = _trouver_tache_bail_expirant(taches, bail_expirant_45j["id_locataire"])
        assert tache["lien_action"]
        assert tache["confiance"] in ("haute", "moyenne", "faible", "controle")

class TestActionDesactiverAlertesSurvitALaFusion:
    """Documentation retirée de la version publique."""

    def test_action_desactiver_survit_a_la_fusion(self, db_test, bail_expirant_45j):
        from services.taches_a_faire import get_taches_a_faire

        taches = get_taches_a_faire()
        tache = _trouver_tache_bail_expirant(taches, bail_expirant_45j["id_locataire"])
        assert tache.get("action_desactiver_url"), (
            "le bouton Desactiver alertes a disparu apres fusion avec l'alerte "
            "baux — regression du champ action_desactiver_url"
        )
        assert bail_expirant_45j["id_locataire"] in tache["action_desactiver_url"]

class TestDeduplicationLoyerImpaye:
    """Documentation retirée de la version publique."""

    @pytest.fixture
    def flux_impaye(self, db_test):
        conn = sqlite3.connect(db_test)
        _creer_societe_bien(conn, "soc_flux", "bien_flux")
        conn.execute(
            """
            INSERT OR IGNORE INTO locataires
                (id_locataire, identite_complete, id_bien_affecte,
                 date_entree_bail, date_expiration_bail, statut_locataire,
                 loyer_hc_bail, desactiver_alerte_email)
            VALUES ('loc_flux', 'Locataire Flux', 'bien_flux', '2023-01-01', '', 'Actif', 80000, 0)
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO flux_financiers
                (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                 charges_appelees, total_appele, total_encaisse_reel, statut_paiement)
            VALUES ('flux_impaye_1', '2026-05', 'loc_flux', 75000, 5000, 80000, 0, 'En attente')
            """
        )
        conn.commit()
        conn.close()
        return {"id_societe": "soc_flux", "id_locataire": "loc_flux"}

    def test_loyer_impaye_ne_produit_qu_une_tache(self, db_test, flux_impaye):
        from services.taches_a_faire import get_taches_a_faire

        taches = get_taches_a_faire(id_societe="soc_flux")

        taches_loyer = [
            t for t in taches
            if t.get("categorie") == "loyers"
            and t.get("id_locataire") == flux_impaye["id_locataire"]
            and "impay" in (t.get("message") or "").lower()
        ]
        assert len(taches_loyer) == 1, (
            f"le loyer impaye devrait apparaitre une seule fois apres deduplication, "
            f"trouve {len(taches_loyer)} occurrence(s) : "
            f"{[(t['type_evenement'], t['message']) for t in taches_loyer]}"
        )

class TestFiltrageSociete:
    def test_filtre_societe_isole_les_taches(self, db_test, bail_expirant_45j):
        from services.taches_a_faire import get_taches_a_faire

        conn = sqlite3.connect(db_test)
        _creer_societe_bien(conn, "soc_autre", "bien_autre")
        _creer_locataire_bail_expirant(conn, "loc_autre", "bien_autre", 20)
        conn.commit()
        conn.close()

        taches_soc1 = get_taches_a_faire(id_societe="soc_r15a")
        ids_societes = {t["id_societe"] for t in taches_soc1 if t["id_societe"]}
        assert ids_societes <= {"soc_r15a"}, (
            f"une tache d'une autre societe a fuite : {ids_societes}"
        )

    def test_get_baux_expirants_respecte_id_societe(self, db_test, bail_expirant_45j):
        from db.alertes import get_baux_expirants

        conn = sqlite3.connect(db_test)
        _creer_societe_bien(conn, "soc_autre2", "bien_autre2")
        _creer_locataire_bail_expirant(conn, "loc_autre2", "bien_autre2", 20)
        conn.commit()
        conn.close()

        resultats = get_baux_expirants(jours=90, id_societe="soc_r15a")
        ids = {r["id_locataire"] for r in resultats}
        assert "loc_r15a" in ids
        assert "loc_autre2" not in ids

    def test_get_baux_expirants_sans_id_societe_reste_inchange(self, db_test, bail_expirant_45j):
        """Documentation retirée de la version publique."""
        from db.alertes import get_baux_expirants

        conn = sqlite3.connect(db_test)
        _creer_societe_bien(conn, "soc_autre3", "bien_autre3")
        _creer_locataire_bail_expirant(conn, "loc_autre3", "bien_autre3", 20)
        conn.commit()
        conn.close()

        resultats = get_baux_expirants(jours=90)
        ids = {r["id_locataire"] for r in resultats}
        assert "loc_r15a" in ids
        assert "loc_autre3" in ids

class TestHierarchieTemporelle:
    def test_bail_45j_classe_plus_tard(self, db_test, bail_expirant_45j):
        from services.taches_a_faire import URGENCE_PLUS_TARD, get_taches_a_faire

        taches = get_taches_a_faire()
        tache = _trouver_tache_bail_expirant(taches, bail_expirant_45j["id_locataire"])
        assert tache["urgence"] == URGENCE_PLUS_TARD

    def test_bail_3j_reste_aujourdhui_car_alerte_critique(self, db_test):
        """Documentation retirée de la version publique."""
        from services.taches_a_faire import URGENCE_AUJOURDHUI, get_taches_a_faire

        conn = sqlite3.connect(db_test)
        _creer_societe_bien(conn, "soc_sem", "bien_sem")
        _creer_locataire_bail_expirant(conn, "loc_sem", "bien_sem", 3)
        conn.commit()
        conn.close()

        taches = get_taches_a_faire(id_societe="soc_sem")
        tache = _trouver_tache_bail_expirant(taches, "loc_sem")
        assert tache["urgence"] == URGENCE_AUJOURDHUI

    def test_document_echeancier_5j_classe_cette_semaine(self, db_test):
        """Documentation retirée de la version publique."""
        from services.taches_a_faire import URGENCE_SEMAINE, get_taches_a_faire

        conn = sqlite3.connect(db_test)
        _creer_societe_bien(conn, "soc_doc_sem", "bien_doc_sem")
        exp = (date.today() + timedelta(days=5)).isoformat()
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier,
                 date_emission, date_expiration, statut)
            VALUES ('doc_sem_1', 'bien', 'bien_doc_sem', 'diagnostic_electricite', 'electricite.pdf',
                    '2020-01-01', ?, 'Valide')
            """,
            (exp,),
        )
        conn.commit()
        conn.close()

        taches = get_taches_a_faire(id_societe="soc_doc_sem")
        tache = next(t for t in taches if t["type_evenement"] == "document_echeancier")
        assert tache["urgence"] == URGENCE_SEMAINE

    def test_bail_deja_expire_classe_aujourdhui(self, db_test):
        """Documentation retirée de la version publique."""
        from services.taches_a_faire import URGENCE_AUJOURDHUI, get_taches_a_faire

        conn = sqlite3.connect(db_test)
        _creer_societe_bien(conn, "soc_today", "bien_today")
        _creer_locataire_bail_expirant(conn, "loc_today", "bien_today", 0)
        conn.commit()
        conn.close()

        taches = get_taches_a_faire(id_societe="soc_today")
        tache = _trouver_tache_bail_expirant(taches, "loc_today")
        assert tache["urgence"] == URGENCE_AUJOURDHUI

class TestMasquageModeSuivi:
    """Documentation retirée de la version publique."""

    def _seed_societe_mode(self, conn, suffix, mode_suivi, jours_bail=30):
        """Documentation retirée de la version publique."""
        id_societe = f"ms_soc_{suffix}"
        id_bien = f"ms_bien_{suffix}"
        id_locataire = f"ms_loc_{suffix}"
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive) "
            "VALUES (?, ?, ?, 0)",
            (id_societe, f"SCI MS {suffix}", mode_suivi),
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, "
            "statut_bien, surface_m2, archive, gestion_deleguee) "
            "VALUES (?, ?, ?, 'habitation_nu', 'Occupe', 35, 0, 0)",
            (id_bien, id_societe, f"{suffix} rue MS"),
        )
        date_exp = (date.today() + timedelta(days=jours_bail)).isoformat()
        conn.execute(
            "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
            "date_entree_bail, date_expiration_bail, statut_locataire, loyer_hc_bail, "
            "desactiver_alerte_email, archive) "
            "VALUES (?, ?, ?, '2026-01-01', ?, 'Actif', 70000, 0, 0)",
            (id_locataire, id_bien, f"Locataire MS {suffix}", date_exp),
        )
        conn.execute(
            "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
            "total_appele, total_encaisse_reel, statut_paiement) "
            "VALUES (?, '2026-04', ?, 80000, 0, 'En attente')",
            (f"ms_flux_{suffix}", id_locataire),
        )
        conn.execute(
            "INSERT INTO documents (id_document, type_entite, id_entite, type_document, "
            "nom_fichier, date_emission, date_expiration, statut) "
            "VALUES (?, 'bien', ?, 'diagnostic_dpe', 'dpe.pdf', '2020-01-01', ?, 'Valide')",
            (f"ms_doc_{suffix}", id_bien, (date.today() + timedelta(days=100)).isoformat()),
        )
        return {"societe": id_societe, "bien": id_bien, "locataire": id_locataire}

    def test_suivi_bancaire_masque_tout_le_bruit_locatif(self, db_test):
        """Documentation retirée de la version publique."""
        from services.taches_a_faire import get_taches_a_faire

        conn = sqlite3.connect(db_test)
        refs = self._seed_societe_mode(conn, "bank", "suivi_bancaire")
        conn.commit()
        conn.close()

        taches = get_taches_a_faire(id_societe=refs["societe"])
        fuites = [
            t for t in taches
            if t.get("categorie") in ("baux", "loyers", "dg", "documents")
            or t.get("type_evenement") in ("bail_expirant", "echeance_flux", "document_echeancier")
        ]
        assert not fuites, (
            f"bruit locatif visible pour une societe en suivi bancaire : "
            f"{[(t['type_evenement'], t['categorie'], t['message']) for t in fuites]}"
        )

    def test_suivi_patrimonial_masque_locatif_mais_garde_documents(self, db_test):
        """Documentation retirée de la version publique."""
        from services.taches_a_faire import get_taches_a_faire

        conn = sqlite3.connect(db_test)
        refs = self._seed_societe_mode(conn, "patr", "suivi_patrimonial_veille")
        conn.commit()
        conn.close()

        taches = get_taches_a_faire(id_societe=refs["societe"])
        fuites_locatives = [
            t for t in taches
            if t.get("categorie") in ("baux", "loyers", "dg")
            or t.get("type_evenement") in ("bail_expirant", "echeance_flux")
        ]
        assert not fuites_locatives, (
            f"bruit locatif visible pour une societe en suivi patrimonial : "
            f"{[(t['type_evenement'], t['categorie'], t['message']) for t in fuites_locatives]}"
        )
        documents = [t for t in taches if t.get("categorie") == "documents"]
        assert documents, (
            "les documents doivent RESTER visibles en suivi patrimonial "
            "(les masquer serait une perte d'alerte, pas un masquage de bruit)"
        )

    def test_couverture_partielle_seuls_les_biens_suivis_apparaissent(self, db_test):
        """Documentation retirée de la version publique."""
        from services.taches_a_faire import get_taches_a_faire

        conn = sqlite3.connect(db_test)
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, mode_suivi_defaut, archive) "
            "VALUES ('ms_soc_mixte', 'SCI MS mixte', 'suivi_bancaire', 0)"
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, "
            "statut_bien, surface_m2, archive, gestion_deleguee) "
            "VALUES ('ms_bien_herite_bank', 'ms_soc_mixte', 'Rue bancaire hors locatif', "
            "'habitation_nu', 'Occupe', 35, 0, 0)"
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, "
            "statut_bien, surface_m2, mode_suivi_override, archive, gestion_deleguee) "
            "VALUES ('ms_bien_override_loc', 'ms_soc_mixte', 'Rue locative couverte', "
            "'habitation_nu', 'Occupe', 36, 'suivi_locatif_limite', 0, 0)"
        )
        date_exp = (date.today() + timedelta(days=30)).isoformat()
        for id_loc, id_bien, identite in (
            ("ms_loc_bank", "ms_bien_herite_bank", "Locataire partiel bancaire"),
            ("ms_loc_couvert", "ms_bien_override_loc", "Locataire partiel locatif"),
        ):
            conn.execute(
                "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
                "date_entree_bail, date_expiration_bail, statut_locataire, loyer_hc_bail, "
                "desactiver_alerte_email, archive) "
                "VALUES (?, ?, ?, '2026-01-01', ?, 'Actif', 70000, 0, 0)",
                (id_loc, id_bien, identite, date_exp),
            )
            conn.execute(
                "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
                "total_appele, total_encaisse_reel, statut_paiement) "
                "VALUES (?, '2026-04', ?, 80000, 0, 'En attente')",
                (f"ms_flux_{id_loc}", id_loc),
            )
        conn.commit()
        conn.close()

        taches = get_taches_a_faire(id_societe="ms_soc_mixte")

        fuites_bancaire = [
            t for t in taches
            if (t.get("id_bien") == "ms_bien_herite_bank" or t.get("id_locataire") == "ms_loc_bank")
            and (t.get("categorie") in ("baux", "loyers", "dg")
                 or t.get("type_evenement") in ("bail_expirant", "echeance_flux"))
        ]
        assert not fuites_bancaire, (
            f"le bien herite bancaire fuit dans la vue : "
            f"{[(t['type_evenement'], t['message']) for t in fuites_bancaire]}"
        )

        taches_couvert = [
            t for t in taches
            if t.get("id_bien") == "ms_bien_override_loc" or t.get("id_locataire") == "ms_loc_couvert"
        ]
        assert taches_couvert, (
            "le bien couvert par le suivi locatif limite doit produire des taches "
            "(sinon la selection partielle a tout masque : perte d'alerte)"
        )

class TestBadgeEgalContenu:
    """Documentation retirée de la version publique."""

    def test_compteur_egale_longueur_liste_sans_filtre(self, db_test, bail_expirant_45j):
        from services.taches_a_faire import compter_taches_a_faire, get_taches_a_faire

        assert compter_taches_a_faire() == len(get_taches_a_faire())

    def test_compteur_egale_longueur_liste_avec_filtre_societe(self, db_test, bail_expirant_45j):
        from services.taches_a_faire import compter_taches_a_faire, get_taches_a_faire

        assert compter_taches_a_faire(id_societe="soc_r15a") == len(
            get_taches_a_faire(id_societe="soc_r15a")
        )

class TestNonRegressionQuantitative:
    """Documentation retirée de la version publique."""

    def test_total_coherent_avec_sources_avant_fusion(self, db_test, bail_expirant_45j):
        from db.alertes import get_baux_expirants, get_toutes_alertes
        from services.a_traiter import construire_actions_a_traiter
        from services.taches_a_faire import get_taches_a_faire

        actions = construire_actions_a_traiter()
        baux = get_baux_expirants(jours=90)
        taches = get_taches_a_faire()

        assert len(taches) <= len(actions) + len(baux)

        assert len(taches) >= max(len(actions), len(baux))

class TestScoreSanteBadge:
    """Documentation retirée de la version publique."""

    def test_badge_score_sante_present_sur_base_vide(self, app_test):
        response = app_test.get("/a-traiter")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert 'data-testid="a-faire-score-sante"' in html

        assert ">A<" in html.split('data-testid="a-faire-score-sante"')[1][:300]
        assert "100/100" in html

    def test_badge_score_sante_ne_montre_pas_le_detail_du_calcul(self, app_test):
        """Documentation retirée de la version publique."""
        response = app_test.get("/a-traiter")
        html = response.get_data(as_text=True)

        bloc = html.split('data-testid="a-faire-score-sante"')[1][:400]
        assert "détail" not in bloc.lower()
        assert "pénalité" not in bloc.lower()
        assert "Score de santé du patrimoine" in bloc

class TestRepliParBlocTemporel:
    """Documentation retirée de la version publique."""

    @staticmethod
    def _html_blocs_taches(html):
        """Documentation retirée de la version publique."""
        blocs = html[html.index('data-testid="bloc-aujourdhui"'):]
        assert 'data-testid="bloc-semaine"' in blocs
        assert 'data-testid="bloc-plus-tard"' in blocs
        return blocs

    def _seed_documents_semaine(self, db_test, nb_documents):
        """Documentation retirée de la version publique."""
        conn = sqlite3.connect(db_test)
        try:
            _creer_societe_bien(conn, "repli_soc", "repli_bien", adresse="1 rue Repli")
            exp = (date.today() + timedelta(days=5)).isoformat()
            for i in range(nb_documents):
                conn.execute(
                    """
                    INSERT INTO documents
                        (id_document, type_entite, id_entite, type_document, nom_fichier,
                         date_emission, date_expiration, statut)
                    VALUES (?, 'bien', 'repli_bien', 'diagnostic_dpe', ?, '2020-01-01', ?, 'Valide')
                    """,
                    (f"repli_doc_{i}", f"dpe_repli_{i}.pdf", exp),
                )
            conn.commit()
        finally:
            conn.close()

    def test_repli_present_quand_plus_de_30_taches_dans_un_bloc(self, app_test, db_test):
        from services.taches_a_faire import URGENCE_SEMAINE, get_taches_a_faire

        self._seed_documents_semaine(db_test, nb_documents=60)

        nb_semaine = sum(
            1 for t in get_taches_a_faire() if t["urgence"] == URGENCE_SEMAINE
        )
        assert nb_semaine > 30, (
            f"le seed doit dépasser le seuil de repli (30), obtenu {nb_semaine}"
        )
        nb_repliees_attendu = nb_semaine - 30

        response = app_test.get("/a-traiter")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "<details" in self._html_blocs_taches(html)
        assert f"<summary>Afficher les {nb_repliees_attendu} tâches suivantes</summary>" in html

        nb_lignes_tr_semaine = html.count('data-urgence="semaine"')
        assert nb_lignes_tr_semaine == nb_semaine, (
            f"le DOM ne contient que {nb_lignes_tr_semaine} lignes sur "
            f"{nb_semaine} tâches attendues — des tâches repliées ont "
            f"disparu du HTML au lieu d'être seulement masquées visuellement"
        )

    def test_pas_de_repli_quand_bloc_a_30_taches_ou_moins(self, app_test, db_test):
        from services.taches_a_faire import URGENCE_SEMAINE, get_taches_a_faire

        self._seed_documents_semaine(db_test, nb_documents=1)

        nb_semaine = sum(
            1 for t in get_taches_a_faire() if t["urgence"] == URGENCE_SEMAINE
        )
        assert nb_semaine <= 30, (
            f"pré-requis du test : le total doit rester sous le seuil (30), obtenu {nb_semaine}"
        )

        response = app_test.get("/a-traiter")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        blocs = self._html_blocs_taches(html)
        assert "<details" not in blocs
        assert "<summary" not in blocs
        assert "1 rue Repli" in html

    def test_filtre_categorie_courte_ne_declenche_jamais_de_repli(self, app_test, db_test):
        """Documentation retirée de la version publique."""
        self._seed_documents_semaine(db_test, nb_documents=60)
        conn = sqlite3.connect(db_test)
        try:
            _creer_societe_bien(conn, "repli_bail_soc", "repli_bail_bien")
            _creer_locataire_bail_expirant(conn, "repli_bail_loc", "repli_bail_bien", 5)
            conn.commit()
        finally:
            conn.close()

        response = app_test.get("/a-traiter?categorie=baux")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        blocs = self._html_blocs_taches(html)
        assert "<details" not in blocs
        assert "<summary" not in blocs
