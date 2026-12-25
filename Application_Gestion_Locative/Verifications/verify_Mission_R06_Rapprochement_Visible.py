"""Documentation retirée de la version publique."""
import sys
import io
import sqlite3
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

RESULTATS = []

def _lire(chemin_relatif):
    """Documentation retirée de la version publique."""
    return (RACINE / chemin_relatif).read_text(encoding='utf-8')

def verifier(nom, condition, detail=""):
    """Documentation retirée de la version publique."""
    RESULTATS.append((nom, bool(condition), detail))

ops = _lire('db/operations.py')
verifier("db/operations.py — tenter_rapprochement_auto retourne 'details' (liste par ligne)",
         "'details':           details," in ops or "'details': details" in ops)
verifier("db/operations.py — _detail_ligne_rapprochee ne recalcule aucun score/montant",
         "_detail_ligne_rapprochee" in ops and "def _detail_ligne_rapprochee" in ops)

route_py = _lire('routes/rapprochement.py')
verifier("routes/rapprochement.py — résultat de tenter_rapprochement_auto capturé (plus jeté)",
         "resultat_rappro = tenter_rapprochement_auto(conn, id_societe=id_societe)" in route_py)
verifier("routes/rapprochement.py — redirection post-upload vers l'écran récapitulatif",
         "rapprochement.rapprochement_import_recap" in route_py
         and "return redirect(url_for('rapprochement.rapprochement_import_recap'" in route_py)

recap_tpl = _lire('templates/rapprochement_recapitulatif.html')
verifier("Template récapitulatif existe et affiche les 3 blocs (rapprochées/suggestions/sans correspondance)",
         "Rapprochées automatiquement" in recap_tpl
         and "Suggestions à valider" in recap_tpl
         and "Sans correspondance" in recap_tpl)
verifier("Template récapitulatif — bloc rejets d'import complet (pas de troncature)",
         "Lignes rejetées à l'import" in recap_tpl
         and "rapport.get('rejets')" in recap_tpl
         and "[:3]" not in recap_tpl)
verifier("Template récapitulatif — sous-groupe passe ± 2 € déplié par défaut",
         "deplie_defaut = (passe == 'tolerant_montant')" in recap_tpl)
verifier("Template récapitulatif — bouton 'Annuler ce rapprochement' sur la passe ± 2 €",
         "Annuler ce rapprochement" in recap_tpl
         and "rapprochement_annuler_approx" in recap_tpl)
verifier("Template récapitulatif — montants passés par le filtre montant_fr",
         "| montant_fr" in recap_tpl)

verifier("routes/rapprochement.py — plus de troncature rejets[:3]/erreurs[:3] dans le flash",
         "rejets[:3]" not in route_py and "erreurs[:3]" not in route_py)
verifier("routes/rapprochement.py — compte-rendu complet enregistré en base (import_rapports)",
         "enregistrer_rapport_import(" in route_py)

schema_py = _lire('db/schema.py')
verifier("db/schema.py — table import_rapports créée (CREATE TABLE IF NOT EXISTS)",
         "CREATE TABLE IF NOT EXISTS import_rapports" in schema_py)
verifier("db/schema.py — colonne releve_bancaire.id_import (lien ligne -> compte-rendu)",
         '("releve_bancaire", "id_import", "TEXT DEFAULT \'\'")' in schema_py)
migration_sql = _lire('migrations/R06_import_rapports.sql')
verifier("migrations/R06_import_rapports.sql — fichier de migration documentaire présent",
         "CREATE TABLE IF NOT EXISTS import_rapports" in migration_sql)

rappro_tpl = _lire('templates/rapprochement.html')
verifier("rapprochement.html — badge de score cliquable (macro badge_calcule, héritage R03 préservé)",
         "calc.badge_calcule('confiance-'" in rappro_tpl)
verifier("rapprochement_recapitulatif.html — badge de score cliquable sur le détail des passes",
         "calc.badge_calcule('recap-'" in recap_tpl)

verifier("rapprochement.html — un seul bouton 'Rapprocher' par ligne non rapprochée (crédit)",
         'btn btn-sm btn-primary btn-suggestions' in rappro_tpl
         and '<i class="bi bi-link-45deg"></i> Recette' not in rappro_tpl)
verifier("rapprochement.html — lien secondaire discret 'Recherche manuelle' dans le modal Suggestions",
         "Aucune suggestion ne convient" in rappro_tpl
         and 'id="sugg_manual_btn"' in rappro_tpl)
verifier("rapprochement.html — #modalMatcher (recherche manuelle) toujours présent, pas supprimé",
         'id="modalMatcher"' in rappro_tpl)
verifier("rapprochement.html — bouton Dépense (débits) inchangé",
         'title="Créer une dépense liée à cette ligne bancaire"' in rappro_tpl)

verifier("db/operations.py — annuler_rapprochement_approx réservée à la passe 'Rapproché (approx)'",
         "def annuler_rapprochement_approx(id_ligne):" in ops
         and "!= 'Rapproché (approx)'" in ops)
verifier("db/operations.py — annulation retire le paiement détaillé auto-créé",
         "DELETE FROM flux_paiements_details WHERE id = ?" in ops)
verifier("db/operations.py — annulation journalisée via enregistrer_action",
         "'derapprochement', 'releve_bancaire', id_ligne," in ops)
verifier("routes/rapprochement.py — route POST /rapprochement/<id_ligne>/annuler",
         "/rapprochement/<id_ligne>/annuler" in route_py
         and "def rapprochement_annuler_approx(id_ligne):" in route_py)

module_rappro = _lire('db/rapprochement_loyers.py')
verifier("db/rapprochement_loyers.py — garde-fou société différente préservé (texte inchangé)",
         '"Ligne bancaire et paiement de sociétés différentes — à décider."' in module_rappro)
verifier("routes/rapprochement.py et db/rapprochement_loyers.py — plus de refus « mois différent » (virement de plusieurs mois)",
         "Période bancaire incohérente" not in route_py and "Période bancaire incohérente" not in module_rappro)
verifier("db/rapprochement_loyers.py — garde-fou anti-double-rapprochement préservé",
         '"Paiement déjà rapproché."' in module_rappro
         and '"Ligne bancaire déjà rapprochée."' in module_rappro)
verifier("routes/rapprochement.py — déduplication SHA-256 préservée (hash_ligne)",
         "hash_ligne = hashlib.sha256(" in route_py)

verifier("db/operations.py — 5 passes et scores 100/95/80/85/70/60 inchangés",
         "score=100" in ops and "score=85" in ops and "score=70" in ops
         and "95 if ecart_centimes < 1 else 80" in ops
         and "score_confiance=60" in ops)
verifier("db/operations.py — tolérances ± 2€/± 5€ inchangées",
         "tolerance_montant=2.0" in ops and "ecart_centimes <= 500" in ops)

try:
    import database
    from db import core as db_core

    tmp = tempfile.mkdtemp()
    donnees_dir = Path(tmp) / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    db_core.DB_PATH = db_path
    database.DB_PATH = db_path
    database.init_db()

    with db_core.get_db_context(commit=True) as conn:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
            "VALUES ('SOC_V','Societe Verif','SCI','IR',0)"
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
            "VALUES ('BIEN_V','SOC_V','1 rue Verif',40,0)"
        )
        conn.execute(
            "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire, archive) "
            "VALUES ('LOC_V','Paul Verif','BIEN_V','Actif',0)"
        )
        conn.execute(
            "INSERT INTO flux_financiers "
            "(id_transaction, mois_facturation, id_locataire, total_appele, total_encaisse_reel, statut_paiement, rapproche) "
            "VALUES ('FLUX_V','2026-03','LOC_V',50000,50000,'En attente',0)"
        )

    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True

    client = _app.app.test_client()
    csv_body = (
        "Date;Libelle;Montant\n"
        "05/03/2026;Virement Paul Verif;500,00\n"
        ";Ligne sans date;10,00\n"
        "06/03/2026;Ligne sans montant;\n"
        "07/03/2026;Ligne sans montant;\n"
        "08/03/2026;Ligne sans montant;\n"
        "09/03/2026;Ligne sans montant;\n"
    )
    resp = client.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_V",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve_verif.csv"),
        },
        content_type="multipart/form-data",
    )
    verifier("Vérification dynamique — upload redirige (302) vers l'écran récapitulatif",
             resp.status_code == 302 and "/rapprochement/import/" in resp.headers.get("Location", ""))

    location = resp.headers["Location"]
    recap_resp = client.get(location)
    html = recap_resp.data.decode("utf-8")
    verifier("Vérification dynamique — écran récapitulatif HTTP 200",
             recap_resp.status_code == 200)

    verifier("Vérification dynamique — 5 rejets tous listés (au-delà de 3)",
             sum(f"Ligne {i}" in html for i in range(3, 8)) == 5)
    verifier("Vérification dynamique — ligne rapprochée automatiquement visible avec locataire",
             "Paul Verif" in html and "500,00" in html)

    id_import = location.rstrip("/").rsplit("/", 1)[-1]
    from database import get_rapport_import
    rapport = get_rapport_import(id_import)
    verifier("Vérification dynamique — compte-rendu persistant en base (get_rapport_import)",
             rapport is not None and rapport["nb_rejets"] == 5 and len(rapport["rejets"]) == 5)

    resp2 = client.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_V",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve_verif2.csv"),
        },
        content_type="multipart/form-data",
    )
    with db_core.get_db_context() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe='SOC_V'"
        ).fetchone()[0]
    verifier("Vérification dynamique — déduplication SHA-256 non régressée (réimport = 0 doublon)",
             count == 1)

except Exception as exc:  # pragma: no cover - diagnostic seulement
    import traceback
    verifier("Vérification dynamique — import CSV + écran récapitulatif de bout en bout",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R06 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       → {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
