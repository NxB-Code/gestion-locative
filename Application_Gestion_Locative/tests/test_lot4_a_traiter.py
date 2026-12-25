"""Documentation retirée de la version publique."""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import a_traiter

def _action(
    priorite,
    module,
    titre,
    *,
    id_societe="soc_1",
    id_bien="bien_1",
    statut="a_verifier",
    source="test",
    annee=2026,
    dedupe_key="",
    mode_gestion="",
    mode_suivi="suivi_complet",
):
    mode_label = {"direct": "Direct", "delegue": "Delegue"}.get(mode_gestion, "")
    return {
        "id": f"{module}-{priorite}-{titre}",
        "dedupe_key": dedupe_key or f"{module}|{titre}|{id_societe}|{id_bien}",
        "source": source,
        "sources": [source],
        "source_label": source,
        "module": module,
        "module_label": module.title(),
        "module_icone": "bi-tag",
        "priorite": priorite,
        "priorite_label": priorite,
        "statut": statut,
        "statut_label": statut,
        "titre": titre,
        "detail": "",
        "entite_label": "SCI Test",
        "lien": "/biens/bien_1/modifier",
        "endpoint": "",
        "params": {},
        "date_echeance": "",
        "annee": annee,
        "confiance": "moyenne",
        "confiance_label": "Confiance moyenne",
        "confiance_detail": "Test",
        "score_confiance": None,
        "mode_action": "operation",
        "mode_action_label": "Action",
        "mode_gestion": mode_gestion,
        "mode_gestion_label": mode_label,
        "mode_gestion_detail": f"Mode {mode_label}" if mode_label else "",
        "mode_suivi": mode_suivi,
        "id_societe": id_societe,
        "nom_societe": "SCI Test",
        "id_bien": id_bien,
        "bien_label": "1 rue Test",
        "id_locataire": "",
        "locataire_label": "",
    }

def test_regroupement_compte_par_priorite_module_et_statut():
    actions = [
        _action("P0", "documents", "Document manquant", statut="a_traiter"),
        _action("P1", "bascule", "Verifier usage"),
        _action("P1", "comptabilite", "Flux non rapproche"),
        _action("P2", "loyers", "Information bail", statut="information"),
    ]

    groupes = a_traiter.regrouper_actions(actions)

    assert groupes["total"] == 4
    assert groupes["par_priorite"] == {"P0": 1, "P1": 2, "P2": 1}
    assert groupes["par_module"]["documents"] == 1
    assert groupes["par_module"]["comptabilite"] == 1
    assert groupes["par_statut"]["a_verifier"] == 2

def test_tri_et_filtres_entite_bien_module_priorite():
    actions = [
        _action("P2", "loyers", "C"),
        _action("P0", "documents", "A", id_bien="bien_2"),
        _action("P1", "documents", "B", id_bien="bien_1"),
        _action("P1", "bascule", "D", id_societe="soc_2", id_bien="bien_3"),
    ]

    filtrees = a_traiter.filtrer_actions(
        actions,
        id_societe="soc_1",
        id_bien="bien_1",
        module="documents",
        priorite="P1",
    )

    assert [a["titre"] for a in filtrees] == ["B"]
    assert filtrees[0]["lien"] == "/biens/bien_1/modifier"

def test_filtres_statut_et_annee_sont_appliques_si_action_datee():
    actions = [
        _action("P1", "documents", "A", statut="a_verifier", annee=2026),
        _action("P1", "documents", "B", statut="information", annee=2026),
        _action("P1", "documents", "C", statut="a_verifier", annee=2027),
        _action("P1", "documents", "D", statut="a_verifier", annee=None),
    ]

    filtrees = a_traiter.filtrer_actions(actions, statut="a_verifier", annee="2026")

    assert [a["titre"] for a in filtrees] == ["A", "D"]

def test_filtres_priorite_p0p1_et_mode_gestion():
    actions = [
        _action("P0", "documents", "Urgence directe", mode_gestion="direct"),
        _action("P1", "comptabilite", "Important direct", mode_gestion="direct"),
        _action("P1", "gestion_deleguee", "Important delegue", mode_gestion="delegue"),
        _action("P2", "documents", "Info directe", mode_gestion="direct"),
    ]

    filtrees = a_traiter.filtrer_actions(actions, priorite="P0P1", mode_gestion="direct")

    assert [a["titre"] for a in filtrees] == ["Urgence directe", "Important direct"]

def test_dedoublonnage_fusionne_sources_et_garde_priorite_max():
    actions = [
        _action("P1", "documents", "Verifier bail", source="alertes", dedupe_key="doc|bail|loc_1"),
        _action("P0", "documents", "Verifier bail", source="saisie_guidee", dedupe_key="doc|bail|loc_1"),
    ]

    dedoublonnees = a_traiter.dedoublonner_actions(actions)

    assert len(dedoublonnees) == 1
    assert dedoublonnees[0]["priorite"] == "P0"
    assert dedoublonnees[0]["sources"] == ["saisie_guidee", "alertes"]
    assert "Saisie guidee" in dedoublonnees[0]["source_label"]
    assert "Alertes" in dedoublonnees[0]["source_label"]

def test_construire_vue_utilise_actions_filtrees_et_compteurs(monkeypatch, db_test):

    annee_du_jour = date.today().year
    actions = [
        _action("P0", "documents", "A", id_bien="bien_1", statut="a_traiter", annee=annee_du_jour),
        _action("P1", "comptabilite", "B", id_bien="bien_2", annee=annee_du_jour),
    ]
    monkeypatch.setattr(a_traiter, "construire_actions_a_traiter", lambda id_societe=None, annee=None: actions)
    monkeypatch.setattr(a_traiter, "get_societes", lambda: [{"id_societe": "soc_1", "nom_societe": "SCI Test"}])
    monkeypatch.setattr(
        a_traiter,
        "get_biens",
        lambda id_societe=None: [{"id_bien": "bien_1", "adresse_complete": "1 rue Test"}],
    )

    vue = a_traiter.construire_vue_a_traiter(id_societe="soc_1", id_bien="bien_1", module="documents")

    assert [a["titre"] for a in vue["actions"]] == ["A"]
    assert vue["regroupements"]["nb_p0"] == 1
    assert vue["filtres"]["module"] == "documents"
    assert vue["filtres"]["mode_gestion"] == ""
    assert vue["modules"] == [("comptabilite", a_traiter.MODULES_A_TRAITER["comptabilite"]), ("documents", a_traiter.MODULES_A_TRAITER["documents"])]
    preset_p0p1 = next(p for p in vue["presets"] if p["id"] == "p0p1")
    assert preset_p0p1["params"]["priorite"] == "P0P1"

def test_pre_comptabilite_remonte_uniquement_controles_sandbox(monkeypatch):
    def _cockpit_stub(id_societe, annee):
        return {
            "actions": [
                {
                    "statut": "manquant",
                    "titre": "Compte bancaire manquant",
                    "detail": "Creer un compte dans le socle.",
                },
                {
                    "statut": "pret",
                    "titre": "Socle et controles principaux prets",
                    "detail": "OK",
                },
            ],
            "documents_sans_mouvement": [{"id_document": "DOC_A"}],
        }

    monkeypatch.setattr(a_traiter, "construire_cockpit_entite", _cockpit_stub)
    actions = a_traiter._actions_depuis_pre_comptabilite(
        None,
        2026,
        {"societes": {"SOC_A": {"id_societe": "SOC_A", "nom_societe": "SCI A"}}, "biens": {}, "locataires": {}},
    )

    titres = [a["titre"] for a in actions]
    assert "Compte bancaire manquant" in titres
    assert "Justificatifs avec montant sans mouvement rapproche" in titres
    assert "Socle et controles principaux prets" not in titres
    assert all(a["mode_action"] == "controle_sandbox" for a in actions)
    assert all(a["confiance"] == "controle" for a in actions)
    assert all(a["lien"] == "/comptabilite/cockpit/SOC_A?annee=2026" for a in actions)

def test_mode_suivi_bancaire_et_patrimonial_retirent_attentes_locatives():
    actions = [
        _action("P1", "bascule", "Generer ou importer le bail", mode_suivi="suivi_bancaire"),
        _action("P1", "documents", "Quittance importee non rattachee", mode_suivi="suivi_patrimonial_veille"),
        _action("P1", "comptabilite", "Loyer non encaisse - Locataire", mode_suivi="suivi_bancaire"),
        _action("P1", "operations", "Operation bancaire non rapprochee", mode_suivi="suivi_bancaire"),
        _action("P2", "documents", "DPE a renouveler", mode_suivi="suivi_patrimonial_veille"),
    ]

    filtrees = a_traiter.filtrer_actions_par_mode_suivi(actions)

    titres = [a["titre"] for a in filtrees]
    assert "Operation bancaire non rapprochee" in titres
    assert "DPE a renouveler" in titres
    assert "Generer ou importer le bail" not in titres
    assert "Quittance importee non rattachee" not in titres
    assert "Loyer non encaisse - Locataire" not in titres

def test_mode_suivi_locatif_limite_reduit_compta_fiscalite_profondes():
    actions = [
        _action("P1", "comptabilite", "Loyer non encaisse - Locataire", mode_suivi="suivi_locatif_limite"),
        _action("P1", "comptabilite", "Regularisation sans decompte", mode_suivi="suivi_locatif_limite"),
        _action("P1", "pre_comptabilite", "Regle pre-comptable manquante", source="pre_comptabilite", mode_suivi="suivi_locatif_limite"),
        _action("P1", "fiscal", "Echeance TVA a verifier", mode_suivi="suivi_locatif_limite"),
    ]

    filtrees = a_traiter.filtrer_actions_par_mode_suivi(actions)

    assert [a["titre"] for a in filtrees] == ["Loyer non encaisse - Locataire"]

def _tache_stub(**overrides):
    base = {
        "id": "tache-1",
        "dedupe_key": "documents|document dpe manquant|soc_1|bien_1",
        "type_evenement": "action_a_traiter",
        "type_label": "Action a traiter",
        "urgence": "aujourdhui",
        "urgence_label": "Aujourd'hui / en retard",
        "categorie": "documents",
        "categorie_label": "Documents",
        "categorie_icone": "bi-folder-check",
        "message": "Document DPE manquant",
        "detail": "",
        "entite": "SCI Test",
        "id_societe": "soc_1",
        "id_bien": "bien_1",
        "id_locataire": "",
        "lien_action": "/biens/bien_1/modifier",
        "endpoint": "",
        "params": {},
        "date_echeance": "",
        "annee": 2026,
        "priorite": "P0",
        "priorite_label": "P0 - Bloquant",
        "statut": "a_traiter",
        "statut_label": "À traiter",
        "confiance": "moyenne",
        "confiance_label": "Confiance moyenne",
        "confiance_detail": "Test",
        "mode_gestion": "direct",
        "mode_gestion_label": "Direct",
        "mode_gestion_detail": "Mode Direct",
        "mode_action": "operation",
        "mode_action_label": "Action",
        "source_origine": "a_traiter",
    }
    base.update(overrides)
    return base

def test_route_a_traiter_rend_actions_et_navigation(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import services.taches_a_faire as service_module

    def _vue_stub(**kwargs):
        return {
            "taches": [_tache_stub()],
            "blocs": {"aujourdhui": [_tache_stub()], "semaine": [], "plus_tard": []},
            "urgence_labels": service_module.URGENCE_LABELS,
            "regroupements": {"total": 1, "nb_aujourdhui": 1, "nb_semaine": 0, "nb_plus_tard": 0},
            "regroupements_globaux": {"total": 1, "nb_aujourdhui": 1, "nb_semaine": 0, "nb_plus_tard": 0},
            "filtres": {
                "id_societe": kwargs.get("id_societe", ""),
                "id_bien": kwargs.get("id_bien", ""),
                "categorie": kwargs.get("categorie", ""),
                "urgence": kwargs.get("urgence", ""),
                "annee": kwargs.get("annee", 2026),
            },
            "societes": [{"id_societe": "soc_1", "nom_societe": "SCI Test"}],
            "biens": [{"id_bien": "bien_1", "adresse_complete": "1 rue Test"}],
            "categories": [("documents", a_traiter.MODULES_A_TRAITER["documents"])],
            "urgences": [
                ("aujourdhui", "Aujourd'hui / en retard"),
                ("semaine", "Cette semaine"),
                ("plus_tard", "Plus tard"),
            ],
            "presets": [
                {"id": "aujourdhui", "label": "Aujourd'hui / en retard", "params": {"urgence": "aujourdhui"}, "actif": False},
                {"id": "semaine", "label": "Cette semaine", "params": {"urgence": "semaine"}, "actif": False},
                {"id": "documents", "label": "Documents", "params": {"categorie": "documents"}, "actif": True},
                {"id": "baux", "label": "Baux", "params": {"categorie": "baux"}, "actif": False},
                {"id": "loyers", "label": "Loyers", "params": {"categorie": "loyers"}, "actif": False},
            ],
        }

    monkeypatch.setattr(service_module, "construire_vue_a_faire", _vue_stub)

    response = app_test.get("/a-traiter?categorie=documents&id_societe=soc_1")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Document DPE manquant" in html
    assert "/biens/bien_1/modifier" in html
    assert "À faire" in html
    assert "option value=\"documents\" selected" in html
    assert 'data-testid="a-faire-filtres-actifs"' in html
    assert "Filtres actifs" in html
    assert "Type: Documents" in html
    assert "Entité: SCI Test" in html
    assert "Réinitialiser" in html
    assert "Confiance moyenne" in html
    assert "<th style=\"width:128px;\">Échéance</th>" in html
    assert "<th style=\"width:154px;\">Confiance</th>" in html
    assert "Action" in html
    assert "Direct" in html
    for label in ["Aujourd'hui / en retard", "Cette semaine", "Documents", "Baux"]:
        assert label in html

def test_route_a_traiter_base_vide_repond_200(app_test):
    response = app_test.get("/a-traiter")

    assert response.status_code == 200

    corps = response.get_data(as_text=True)
    assert '<h4 class="mb-1"><i class="bi bi-list-check me-1"></i>À faire</h4>' in corps

def test_actions_comptables_contextualisent_les_liens(monkeypatch):
    monkeypatch.setattr(
        a_traiter,
        "loyers_non_encaisses",
        lambda id_societe=None, annee=None: [{
            "locataire": "Loc A",
            "id_locataire": "LOC_A",
            "id_societe": "soc_1",
            "id_bien": "bien_1",
            "mois_facturation": "2026-01",
            "ecart_centimes": 12000,
            "jours_retard": 45,
        }],
    )
    monkeypatch.setattr(
        a_traiter,
        "flux_non_rapproches",
        lambda id_societe=None, annee=None: [{
            "locataire": "Loc B",
            "id_flux": "FLUX_1",
            "id_locataire": "LOC_B",
            "id_societe": "soc_1",
            "id_bien": "bien_2",
            "mois_facturation": "2026-02",
            "montant_centimes": 89000,
        }],
    )
    monkeypatch.setattr(
        a_traiter,
        "regul_sans_justificatif",
        lambda id_societe=None, annee=None: [{
            "locataire": "Loc C",
            "id_reg": "REG_1",
            "id_locataire": "LOC_C",
            "id_societe": "soc_1",
            "id_bien": "bien_3",
            "annee": 2026,
            "ecart_centimes": 5100,
        }],
    )
    monkeypatch.setattr(
        a_traiter,
        "paiements_tiers_sans_document",
        lambda id_societe=None, annee=None: [{
            "tiers": "Syndic A",
            "id_societe": "soc_1",
            "id_bien": "bien_4",
            "date": "2026-03-01",
            "montant_centimes": 15000,
        }, {
            "tiers": "Assurance B",
            "type_paiement": "depense_a_categoriser",
            "id_depense": "DEP_1",
            "id_societe": "soc_1",
            "id_bien": "bien_4",
            "date": "2026-03-02",
            "montant_centimes": 7500,
        }],
    )
    monkeypatch.setattr(
        a_traiter,
        "ecarts_de_montant",
        lambda id_societe=None, annee=None: [{
            "type_origine": "flux_loyer_attendu",
            "id_societe": "soc_1",
            "id_bien": "bien_5",
            "id_locataire": "LOC_D",
            "ecart_centimes": 2000,
        }],
    )

    actions = a_traiter._actions_depuis_comptabilite(
        "soc_1",
        2026,
        {"societes": {}, "biens": {}, "locataires": {}},
    )
    liens = {a["titre"]: a["lien"] for a in actions}

    assert liens["Loyer non encaisse - Loc A"] == "/relances/LOC_A"
    assert "id_societe=soc_1" in liens["Flux encaisse non rapproche - Loc B"]
    assert "id_bien=bien_2" in liens["Flux encaisse non rapproche - Loc B"]
    assert "id_locataire=LOC_B" in liens["Flux encaisse non rapproche - Loc B"]
    assert "annee=2026" in liens["Flux encaisse non rapproche - Loc B"]
    assert liens["Regularisation sans decompte - Loc C"].startswith("/regularisation?")
    assert "q=LOC_C" in liens["Regularisation sans decompte - Loc C"]
    assert "annee=2026" in liens["Regularisation sans decompte - Loc C"]
    assert liens["Paiement tiers sans document - Syndic A"] == "/documents?entite=soc_1"
    assert liens["Depense a categoriser - Assurance B"] == "/depenses?societe=soc_1"
    assert liens["Ecart de montant a verifier - flux_loyer_attendu"].startswith("/comptabilite/rapprochements?")
    assert "id_societe=soc_1" in liens["Ecart de montant a verifier - flux_loyer_attendu"]
    assert "annee=2026" in liens["Ecart de montant a verifier - flux_loyer_attendu"]

def test_creer_action_indique_mode_direct_ou_delegue():
    indexes = {
        "societes": {"soc_1": {"id_societe": "soc_1", "nom_societe": "SCI Test"}},
        "biens": {
            "bien_direct": {
                "id_bien": "bien_direct",
                "id_societe": "soc_1",
                "adresse_complete": "1 rue Direct",
                "gestion_deleguee": 0,
            },
            "bien_delegue": {
                "id_bien": "bien_delegue",
                "id_societe": "soc_1",
                "adresse_complete": "2 rue Deleguee",
                "gestion_deleguee": 1,
            },
        },
        "locataires": {},
    }

    direct = a_traiter._creer_action(
        source="test",
        module="comptabilite",
        priorite="P1",
        statut="a_verifier",
        titre="Flux locataire a verifier",
        id_bien="bien_direct",
        indexes=indexes,
    )
    delegue = a_traiter._creer_action(
        source="test",
        module="gestion_deleguee",
        priorite="P1",
        statut="a_verifier",
        titre="CRG a verifier",
        lien="/gestion-deleguee/versement/nouveau?id_bien=bien_delegue",
        indexes=indexes,
    )

    assert direct["mode_gestion"] == "direct"
    assert direct["mode_gestion_label"] == "Direct"
    assert delegue["id_bien"] == "bien_delegue"
    assert delegue["mode_gestion"] == "delegue"
    assert delegue["mode_gestion_label"] == "Delegue"

def test_actions_comptables_excluent_flux_locataire_sur_bien_delegue(monkeypatch):
    indexes = {
        "societes": {},
        "biens": {
            "bien_direct": {"id_bien": "bien_direct", "gestion_deleguee": 0},
            "bien_delegue": {"id_bien": "bien_delegue", "gestion_deleguee": 1},
        },
        "locataires": {},
    }
    monkeypatch.setattr(
        a_traiter,
        "loyers_non_encaisses",
        lambda id_societe=None, annee=None: [
            {
                "locataire": "Loc Direct",
                "id_locataire": "LOC_DIRECT",
                "id_societe": "soc_1",
                "id_bien": "bien_direct",
                "mois_facturation": "2026-01",
                "ecart_centimes": 12000,
                "jours_retard": 90,
            },
            {
                "locataire": "Loc Delegue",
                "id_locataire": "LOC_DELEGUE",
                "id_societe": "soc_1",
                "id_bien": "bien_delegue",
                "mois_facturation": "2026-01",
                "ecart_centimes": 12000,
                "jours_retard": 90,
            },
        ],
    )
    monkeypatch.setattr(
        a_traiter,
        "flux_non_rapproches",
        lambda id_societe=None, annee=None: [
            {
                "locataire": "Flux Direct",
                "id_flux": "FLUX_DIRECT",
                "id_locataire": "LOC_DIRECT",
                "id_societe": "soc_1",
                "id_bien": "bien_direct",
                "mois_facturation": "2026-02",
                "montant_centimes": 89000,
            },
            {
                "locataire": "Flux Delegue",
                "id_flux": "FLUX_DELEGUE",
                "id_locataire": "LOC_DELEGUE",
                "id_societe": "soc_1",
                "id_bien": "bien_delegue",
                "mois_facturation": "2026-02",
                "montant_centimes": 89000,
            },
        ],
    )
    monkeypatch.setattr(a_traiter, "regul_sans_justificatif", lambda id_societe=None, annee=None: [])
    monkeypatch.setattr(a_traiter, "paiements_tiers_sans_document", lambda id_societe=None, annee=None: [])
    monkeypatch.setattr(a_traiter, "ecarts_de_montant", lambda id_societe=None, annee=None: [])

    actions = a_traiter._actions_depuis_comptabilite("soc_1", 2026, indexes)
    titres = [a["titre"] for a in actions]

    assert "Loyer non encaisse - Loc Direct" in titres
    assert "Flux encaisse non rapproche - Flux Direct" in titres
    assert all("Delegue" not in titre for titre in titres)

def test_versement_gestionnaire_sans_crg_reste_controle_delegue(monkeypatch):
    indexes = {
        "societes": {},
        "biens": {"bien_delegue": {"id_bien": "bien_delegue", "gestion_deleguee": 1}},
        "locataires": {},
    }
    monkeypatch.setattr(a_traiter, "loyers_non_encaisses", lambda id_societe=None, annee=None: [])
    monkeypatch.setattr(a_traiter, "flux_non_rapproches", lambda id_societe=None, annee=None: [])
    monkeypatch.setattr(a_traiter, "regul_sans_justificatif", lambda id_societe=None, annee=None: [])
    monkeypatch.setattr(
        a_traiter,
        "paiements_tiers_sans_document",
        lambda id_societe=None, annee=None: [{
            "type_paiement": "versement_gestionnaire",
            "tiers": "Cabinet Delegue",
            "id_paiement": "VERS_1",
            "id_societe": "soc_1",
            "id_bien": "bien_delegue",
            "date": "2026-03-01",
            "montant_centimes": 150000,
        }],
    )
    monkeypatch.setattr(a_traiter, "ecarts_de_montant", lambda id_societe=None, annee=None: [])

    actions = a_traiter._actions_depuis_comptabilite("soc_1", 2026, indexes)

    assert len(actions) == 1
    action = actions[0]
    assert action["titre"] == "Versement gestionnaire sans CRG - Cabinet Delegue"
    assert action["module"] == "gestion_deleguee"
    assert action["mode_gestion"] == "delegue"
    assert action["mode_action"] == "controle"
    assert "sans relance locataire" in action["confiance_detail"]
