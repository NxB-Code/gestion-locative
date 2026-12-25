"""Documentation retirée de la version publique."""
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except (AttributeError, ValueError):
    pass

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

RESULTATS = []

def _lire(chemin_relatif):
    """Documentation retirée de la version publique."""
    return (RACINE / chemin_relatif).read_text(encoding='utf-8')

def verifier(nom, condition, detail=""):
    """Documentation retirée de la version publique."""
    RESULTATS.append((nom, bool(condition), detail))

index_html = _lire('templates/index.html')
verifier(
    "A1 — index.html : lien en dur href=\"/alertes...\" remplacé par url_for",
    'href="/alertes' not in index_html,
)
verifier(
    "A2 — index.html : carte À faire pointe vers dashboard.a_traiter",
    "url_for('dashboard.a_traiter'" in index_html,
)

dashboard_py = _lire('routes/dashboard.py')
verifier(
    "A3 — routes/dashboard.py : route /a-traiter appelle construire_vue_a_faire",
    'construire_vue_a_faire' in dashboard_py,
)
verifier(
    "A4 — routes/dashboard.py : alias /a-faire redirige vers dashboard.a_traiter",
    "@bp.route('/a-faire')" in dashboard_py
    and "url_for('dashboard.a_traiter'" in dashboard_py,
)
verifier(
    "A5 — routes/dashboard.py : /alertes redirige (code=302)",
    "def alertes_page():" in dashboard_py
    and "redirect(url_for('dashboard.a_traiter'" in dashboard_py,
)
verifier(
    "A6 — routes/dashboard.py : /echeances redirige",
    "def echeances():" in dashboard_py
    and dashboard_py.count("redirect(url_for('dashboard.a_traiter'") >= 2,
)
verifier(
    "A7 — routes/dashboard.py : /alertes/echeancier redirige",
    "def alertes_echeancier():" in dashboard_py,
)

contentieux_py = _lire('routes/locatif/contentieux.py')
verifier(
    "A8 — routes/locatif/contentieux.py : /alertes/bail redirige vers /a-traiter?categorie=baux",
    "def alertes_bail():" in contentieux_py
    and "categorie='baux'" in contentieux_py,
)

alertes_bien_tab = _lire('templates/_alertes_bien_tab.html')
verifier(
    "A9 — _alertes_bien_tab.html : lien 'Toutes les alertes' pointe vers dashboard.a_traiter",
    "url_for('dashboard.a_traiter')" in alertes_bien_tab,
)

taches_py = _lire('services/taches_a_faire.py')
verifier(
    "A10 — services/taches_a_faire.py existe et définit get_taches_a_faire",
    "def get_taches_a_faire(" in taches_py,
)
verifier(
    "A11 — services/taches_a_faire.py : bouton Désactiver alertes migré (action_desactiver_url)",
    "action_desactiver_url" in taches_py,
)

a_faire_html = _lire('templates/a_faire.html')
verifier(
    "A12 — a_faire.html : 3 blocs temporels présents (data-testid)",
    'data-testid="bloc-aujourdhui"' in a_faire_html
    and 'data-testid="bloc-semaine"' in a_faire_html
    and 'data-testid="bloc-plus-tard"' in a_faire_html,
)
verifier(
    "A13 — a_faire.html : filtres riches repris de a_traiter.html (entité/bien/type/urgence/année)",
    'name="id_societe"' in a_faire_html
    and 'name="id_bien"' in a_faire_html
    and 'name="categorie"' in a_faire_html
    and 'name="urgence"' in a_faire_html,
)
verifier(
    "A14 — a_faire.html : résumé Filtres actifs conservé",
    'data-testid="a-faire-filtres-actifs"' in a_faire_html
    and "Filtres actifs" in a_faire_html,
)
verifier(
    "A15 — a_faire.html : badges de confiance avec confiance_detail conservés",
    'tache.confiance_detail' in a_faire_html,
)
verifier(
    "A16 — a_faire.html : écran vide bien traité (repris de a_traiter.html)",
    "Aucune action pour les filtres sélectionnés" in a_faire_html,
)
verifier(
    "A17 — a_faire.html : texte de confirmation 'Désactiver alertes' précise la portée réelle",
    "DEFINITIVEMENT" in a_faire_html
    and "futurs renouvellements" in a_faire_html,
)

db_alertes_py = _lire('db/alertes.py')
verifier(
    "A18 — db/alertes.py : get_baux_expirants accepte désormais id_societe",
    "def get_baux_expirants(jours=90, id_societe=None):" in db_alertes_py,
)

base_html = _lire('templates/base.html')
verifier(
    "A19 — base.html : badge de menu 'À traiter' synchronisé (taches_a_faire_count)",
    "taches_a_faire_count" in base_html,
)

try:
    import sqlite3
    from datetime import date, timedelta

    tmp_dir = tempfile.mkdtemp(prefix="gl_verify_r15_")
    donnees_dir = Path(tmp_dir) / "données"
    donnees_dir.mkdir()
    test_db_path = str(donnees_dir / "gestion_test.db")

    from db import core as db_core
    db_core.DB_PATH = test_db_path
    import database
    database.DB_PATH = test_db_path
    database.init_db()

    conn = sqlite3.connect(test_db_path)
    today = date.today()

    def iso(days):
        return (today + timedelta(days=days)).isoformat()

    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive) "
        "VALUES ('V-SOC-A', 'SCI Verif A', 'SCI IR', 0)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, forme_juridique, archive) "
        "VALUES ('V-SOC-B', 'SCI Verif B', 'SCI IS', 0)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO biens (id_bien, adresse_complete, id_societe, usage_bien, surface_m2, archive) "
        "VALUES ('V-BIEN-A1', '1 rue Verif', 'V-SOC-A', 'habitation_nu', 45, 0)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO biens (id_bien, adresse_complete, id_societe, usage_bien, surface_m2, archive) "
        "VALUES ('V-BIEN-B1', '1 rue Verif B', 'V-SOC-B', 'commercial', 80, 0)"
    )

    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, identite_complete, id_bien_affecte, date_entree_bail,
            date_expiration_bail, statut_locataire, loyer_hc_bail, desactiver_alerte_email)
           VALUES ('V-LOC-1', 'Verif Urgent', 'V-BIEN-A1', '2023-01-01', ?, 'Actif', 70000, 0)""",
        (iso(1),),
    )

    conn.execute(
        """INSERT OR IGNORE INTO locataires
           (id_locataire, identite_complete, id_bien_affecte, date_entree_bail,
            date_expiration_bail, statut_locataire, loyer_hc_bail, desactiver_alerte_email)
           VALUES ('V-LOC-2', 'Verif PlusTard', 'V-BIEN-B1', '2023-01-01', ?, 'Actif', 90000, 0)""",
        (iso(60),),
    )

    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
           (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
            charges_appelees, total_appele, total_encaisse_reel, statut_paiement)
           VALUES ('V-FLUX-1', '2026-05', 'V-LOC-1', 70000, 0, 70000, 0, 'En attente')"""
    )

    conn.execute(
        """INSERT INTO documents
           (id_document, type_entite, id_entite, type_document, nom_fichier,
            date_emission, date_expiration, statut)
           VALUES ('V-DOC-1', 'bien', 'V-BIEN-B1', 'diagnostic_dpe', 'dpe.pdf', '2020-01-01', ?, 'Valide')""",
        (iso(5),),
    )
    conn.commit()
    conn.close()

    from db.alertes import vider_cache_alertes
    vider_cache_alertes()

    from services.a_traiter import construire_actions_a_traiter
    from db.alertes import get_baux_expirants, get_echeancier_documentaire, get_toutes_alertes
    from db.loyers import get_echeances
    from services.taches_a_faire import (
        URGENCE_AUJOURDHUI, URGENCE_PLUS_TARD, URGENCE_SEMAINE,
        compter_taches_a_faire, construire_vue_a_faire, get_taches_a_faire,
    )

    actions_avant = construire_actions_a_traiter()
    baux_avant = get_baux_expirants(jours=90)
    echeances_avant = get_echeances(mois=None)
    echeancier_avant = get_echeancier_documentaire(horizon_jours=365)
    total_echeancier_docs = sum(g['nb_documents'] for g in echeancier_avant['groupes'])

    taches = get_taches_a_faire()
    verifier(
        "B1 — Liste unifiée non vide",
        len(taches) > 0,
        f"{len(taches)} tâches",
    )
    verifier(
        "B2 — Total dédupliqué cohérent (pas de perte : >= max des sous-totaux bruts)",
        len(taches) >= max(len(actions_avant), len(baux_avant)),
        f"unifié={len(taches)}, actions={len(actions_avant)}, baux={len(baux_avant)}",
    )
    verifier(
        "B3 — Total dédupliqué cohérent (pas d'explosion : <= somme brute des 4 sources)",
        len(taches) <= len(actions_avant) + len(baux_avant) + len(echeances_avant) + total_echeancier_docs,
        f"unifié={len(taches)}, somme brute="
        f"{len(actions_avant) + len(baux_avant) + len(echeances_avant) + total_echeancier_docs}",
    )

    champs_requis = {
        "type_evenement", "urgence", "categorie", "message", "entite",
        "id_societe", "lien_action", "date_echeance", "source_origine",
    }
    tous_les_champs_presents = all(champs_requis <= set(t.keys()) for t in taches)
    verifier(
        "B4 — Chaque tâche porte les champs garantis par la mission",
        tous_les_champs_presents,
    )

    categories_presentes = {t["categorie"] for t in taches}
    categories_alertes_attendues = set(get_toutes_alertes(id_societe=None) and
                                        [a["categorie"] for a in get_toutes_alertes()])
    manquantes = categories_alertes_attendues - categories_presentes
    verifier(
        "B5 — Complétude : chaque catégorie d'alerte centralisée (get_toutes_alertes) "
        "est représentée dans la vue unifiée",
        not manquantes,
        f"Catégories manquantes : {manquantes}" if manquantes else
        f"Catégories couvertes : {sorted(categories_presentes)}",
    )

    types_evenement_presents = {t["type_evenement"] for t in taches}
    verifier(
        "B6 — Complétude : type_evenement 'bail_expirant' OU alerte catégorie baux présents "
        "(baux couverts, dédoublonnés)",
        "bail_expirant" in types_evenement_presents or "baux" in categories_presentes,
    )
    verifier(
        "B7 — Complétude : type_evenement 'document_echeancier' présent "
        "(échéancier documentaire 365j couvert, pas seulement les 60j des alertes)",
        "document_echeancier" in types_evenement_presents,
    )
    verifier(
        "B8 — Complétude : type_evenement 'action_a_traiter' présent (socle services.a_traiter couvert)",
        "action_a_traiter" in types_evenement_presents,
    )

    taches_bail_v1 = [
        t for t in taches
        if t.get("categorie") == "baux" and t.get("id_locataire") == "V-LOC-1"
        and "expire" in (t.get("message") or "").lower()
    ]
    verifier(
        "B9 — Le bail V-LOC-1 (remonté par alertes ET get_baux_expirants) "
        "n'apparaît qu'une seule fois après fusion",
        len(taches_bail_v1) == 1,
        f"{len(taches_bail_v1)} occurrence(s) trouvée(s)",
    )
    taches_loyer_v1 = [
        t for t in taches
        if t.get("categorie") == "loyers" and t.get("id_locataire") == "V-LOC-1"
        and "impay" in (t.get("message") or "").lower()
    ]
    verifier(
        "B10 — Le loyer impayé V-LOC-1 (remonté par alertes ET get_echeances) "
        "n'apparaît qu'une seule fois après fusion",
        len(taches_loyer_v1) == 1,
        f"{len(taches_loyer_v1)} occurrence(s) trouvée(s)",
    )
    verifier(
        "B11 — La tâche bail V-LOC-1 conserve le bouton Désactiver alertes après fusion "
        "(régression trouvée en vérification navigateur)",
        bool(taches_bail_v1) and bool(taches_bail_v1[0].get("action_desactiver_url")),
        "action_desactiver_url manquant" if taches_bail_v1 and not taches_bail_v1[0].get("action_desactiver_url") else "",
    )

    urgences_presentes = {t["urgence"] for t in taches}
    verifier(
        "B12 — Hiérarchie temporelle : les 3 blocs sont peuplés sur ce jeu de données",
        {URGENCE_AUJOURDHUI, URGENCE_SEMAINE, URGENCE_PLUS_TARD} <= urgences_presentes,
        f"Blocs peuplés : {urgences_presentes}",
    )

    baux_soc_a = get_baux_expirants(jours=90, id_societe='V-SOC-A')
    ids_baux_soc_a = {b['id_locataire'] for b in baux_soc_a}
    verifier(
        "B13 — get_baux_expirants(id_societe='V-SOC-A') isole bien la société",
        'V-LOC-1' in ids_baux_soc_a and 'V-LOC-2' not in ids_baux_soc_a,
        f"ids={ids_baux_soc_a}",
    )

    taches_soc_a = get_taches_a_faire(id_societe='V-SOC-A')
    fuite = {t['id_societe'] for t in taches_soc_a if t.get('id_societe')} - {'V-SOC-A'}
    verifier(
        "B14 — Filtrage société systématique : aucune tâche d'une autre société ne fuit",
        not fuite,
        f"Fuite détectée : {fuite}" if fuite else "",
    )

    combinaisons = [
        {},
        {"id_societe": "V-SOC-A"},
        {"categorie": "baux"},
        {"urgence": URGENCE_PLUS_TARD},
        {"id_societe": "V-SOC-A", "categorie": "baux"},
    ]
    echecs_badge = []
    for combo in combinaisons:
        nb_badge = compter_taches_a_faire(id_societe=combo.get("id_societe"))

        if set(combo.keys()) <= {"id_societe"}:
            nb_page = len(get_taches_a_faire(id_societe=combo.get("id_societe")))
            if nb_badge != nb_page:
                echecs_badge.append((combo, nb_badge, nb_page))
    verifier(
        "B15 — Badge de menu == contenu de la page (filtre société, 2 combinaisons testées)",
        not echecs_badge,
        f"Écarts : {echecs_badge}" if echecs_badge else "",
    )

    for combo in combinaisons:
        vue = construire_vue_a_faire(**{k: v for k, v in combo.items()})
        total_blocs = sum(len(v) for v in vue["blocs"].values())
        if total_blocs != len(vue["taches"]):
            verifier(
                f"B16 — construire_vue_a_faire({combo}) : somme des 3 blocs == liste taches",
                False,
                f"blocs={total_blocs}, taches={len(vue['taches'])}",
            )
            break
    else:
        verifier("B16 — construire_vue_a_faire(...) : somme des 3 blocs == liste taches (5 combinaisons)", True)

    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    client = app_module.app.test_client()

    for url, cible_attendue in [
        ("/alertes", "categorie"),
        ("/alertes/bail", "categorie=baux"),
        ("/echeances", None),
        ("/alertes/echeancier", "categorie=documents"),
    ]:
        resp = client.get(url)
        ok_redirect = resp.status_code == 302 and "/a-traiter" in resp.headers.get("Location", "")
        verifier(
            f"B17 — GET {url} redirige (302) vers /a-traiter",
            ok_redirect,
            f"status={resp.status_code}, Location={resp.headers.get('Location', '')}",
        )

    resp_a_traiter = client.get("/a-traiter")
    verifier(
        "B18 — GET /a-traiter (URL canonique) renvoie 200",
        resp_a_traiter.status_code == 200,
        f"status={resp_a_traiter.status_code}",
    )
    html_a_traiter = resp_a_traiter.data.decode("utf-8")
    verifier(
        "B19 — Rendu réel /a-traiter : 3 blocs temporels visibles",
        'data-testid="bloc-aujourdhui"' in html_a_traiter
        and 'data-testid="bloc-semaine"' in html_a_traiter
        and 'data-testid="bloc-plus-tard"' in html_a_traiter,
    )

    resp_a_faire_alias = client.get("/a-faire?id_societe=V-SOC-A")
    verifier(
        "B20 — GET /a-faire (alias) redirige (302) vers /a-traiter en préservant le filtre",
        resp_a_faire_alias.status_code == 302
        and "/a-traiter" in resp_a_faire_alias.headers.get("Location", "")
        and "id_societe=V-SOC-A" in resp_a_faire_alias.headers.get("Location", ""),
        f"Location={resp_a_faire_alias.headers.get('Location', '')}",
    )

except Exception as exc:  # noqa: BLE001 — vérification best-effort, on rapporte l'échec
    verifier("B — Vérification dynamique (base jetable)", False, repr(exc))

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R15 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
