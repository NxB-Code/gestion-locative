"""Documentation retirée de la version publique."""
import sys
import io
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

schema_py = _lire('db/schema.py')
verifier("db/schema.py — colonne journal_audit.est_automatique ajoutée (ALTER TABLE idempotent)",
         "ALTER TABLE journal_audit ADD COLUMN est_automatique INTEGER NOT NULL DEFAULT 0" in schema_py
         and "'est_automatique' not in _ja_cols" in schema_py)
verifier("db/schema.py — colonne journal_audit.id_societe ajoutée (ALTER TABLE idempotent)",
         "ALTER TABLE journal_audit ADD COLUMN id_societe TEXT" in schema_py
         and "'id_societe' not in _ja_cols" in schema_py)
verifier("db/schema.py — index idx_audit_auto sur (est_automatique, id_societe)",
         "CREATE INDEX IF NOT EXISTS idx_audit_auto ON journal_audit(est_automatique, id_societe)" in schema_py)

ops = _lire('db/operations.py')
verifier("db/operations.py — journaliser_action_auto existe avec la signature attendue",
         "def journaliser_action_auto(type_action, entite_type, entite_id=''," in ops)
verifier("db/operations.py — journaliser_action_auto est documentée (docstring)",
         '"""Journalise une action déclenchée automatiquement par le logiciel' in ops)
verifier("db/operations.py — journaliser_action_auto réutilise enregistrer_action (pas de duplication d'écriture)",
         "return enregistrer_action(" in ops)
verifier("db/operations.py — enregistrer_action étendue (est_automatique, id_societe en position finale)",
         "est_automatique=0, id_societe=None):" in ops)

route_py = _lire('routes/rapprochement.py')
verifier("routes/rapprochement.py — journaliser_action_auto importé et réellement appelé (pas juste défini)",
         "journaliser_action_auto,\n" in route_py
         and "journaliser_action_auto(\n" in route_py)
verifier("routes/rapprochement.py — _journaliser_rapprochements_auto appelée après le commit de l'import",
         "_journaliser_rapprochements_auto(resultat_rappro, id_societe)" in route_py)
verifier("routes/rapprochement.py — une entrée PAR ligne rapprochée (boucle 'for d in details', pas d'agrégation)",
         "for d in details:" in route_py)
verifier("routes/rapprochement.py — aucune modification des 5 passes de tenter_rapprochement_auto",
         "score=100" in ops and "score=85" in ops and "score=70" in ops
         and "score_confiance=60" in ops)

verifier("db/operations.py — get_journal_audit accepte est_automatique et id_societe",
         "def get_journal_audit(limite=100, entite_type=None, entite_id=None,\n"
         "                      type_action=None, date_debut=None, date_fin=None,\n"
         "                      offset=0, recherche=None, est_automatique=None,\n"
         "                      id_societe=None):" in ops)
verifier("db/operations.py — compter_journal_audit accepte est_automatique et id_societe",
         "est_automatique=None, id_societe=None):" in ops
         and "def compter_journal_audit(" in ops)

param_py = _lire('routes/parametres.py')
verifier("routes/parametres.py — route journal_actions_auto_page sur /journal/automatique",
         "@bp.route('/journal/automatique')" in param_py
         and "def journal_actions_auto_page():" in param_py)
verifier("routes/parametres.py — la route filtre est_automatique=True (jamais les actions manuelles)",
         "est_automatique=True," in param_py)

tpl_auto = _lire('templates/journal_actions_auto.html')
verifier("templates/journal_actions_auto.html — phrase complète affichée (pas un tableau technique)",
         "{{ e.description }}" in tpl_auto and "<table" not in tpl_auto)
verifier("templates/journal_actions_auto.html — badge AUTOMATIQUE distinct visuellement",
         "AUTOMATIQUE" in tpl_auto)
verifier("templates/journal_actions_auto.html — lien cliquable vers l'objet concerné",
         'href="{{ e.lien_objet }}"' in tpl_auto)
verifier("templates/journal_actions_auto.html — filtre société en premier, server-side (formulaire GET)",
         'method="GET"' in tpl_auto and 'name="id_societe"' in tpl_auto)
verifier("templates/journal_actions_auto.html — filtre période présent",
         'name="date_debut"' in tpl_auto and 'name="date_fin"' in tpl_auto)
verifier("templates/journal_actions_auto.html — pas de bouton de purge sur ce nouvel écran",
         "purger" not in tpl_auto.lower())

index_html = _lire('templates/index.html')
verifier("templates/index.html — lien vers le nouvel écran, construit via url_for (pas de href en dur)",
         "url_for('parametres.journal_actions_auto_page')" in index_html
         and "Ce que le logiciel a fait" in index_html)

tpl_technique = _lire('templates/journal_audit.html')
verifier("templates/journal_audit.html — route/endpoint technique inchangés (journal_audit_page préservée)",
         "journal_audit_page" in param_py)
verifier("templates/journal_audit.html — purge toujours présente et inchangée (case de confirmation R04)",
         "confirmation_purge_journal" in tpl_technique and "btnPurgerJournal" in tpl_technique)
verifier("templates/journal_audit.html — retour arrière mode de suivi toujours présent",
         "journal_retour_mode_suivi" in tpl_technique)
verifier("templates/journal_audit.html — lien croisé ajouté vers la vue automatique",
         "journal_actions_auto_page" in tpl_technique)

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
            "VALUES ('SOC_R05V','Societe Verif R05','SCI','IR',0)"
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
            "VALUES ('BIEN_R05V','SOC_R05V','1 rue Verif R05',40,0)"
        )
        conn.execute(
            "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire, archive) "
            "VALUES ('LOC_R05V','Nadia Verif','BIEN_R05V','Actif',0)"
        )
        conn.execute(
            "INSERT INTO flux_financiers "
            "(id_transaction, mois_facturation, id_locataire, total_appele, total_encaisse_reel, statut_paiement, rapproche) "
            "VALUES ('FLUX_R05V','2026-03','LOC_R05V',50000,50000,'En attente',0)"
        )

    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True

    client = _app.app.test_client()
    csv_body = "Date;Libelle;Montant\n05/03/2026;Virement Nadia Verif;500,00\n"
    resp = client.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_R05V",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve_r05_verif.csv"),
        },
        content_type="multipart/form-data",
    )
    verifier("Vérification dynamique — upload déclenche bien un rapprochement (redirection 302 vers récapitulatif)",
             resp.status_code == 302 and "/rapprochement/import/" in resp.headers.get("Location", ""))

    from database import get_journal_audit
    entries = get_journal_audit(est_automatique=True, id_societe='SOC_R05V')
    verifier("Vérification dynamique — une entrée journal_audit créée avec est_automatique=1",
             len(entries) == 1)
    if entries:
        e = entries[0]
        verifier("Vérification dynamique — id_societe renseigné sur l'entrée créée",
                 e.get('id_societe') == 'SOC_R05V')
        verifier("Vérification dynamique — description en français complet (pas de code technique brut)",
                 bool(e.get('description'))
                 and 'Nadia Verif' in e['description']
                 and 'rapprochement_auto_passe' not in e['description'])
        verifier("Vérification dynamique — type_action = rapprochement_auto",
                 e.get('type_action') == 'rapprochement_auto')

    recap_resp = client.get('/journal/automatique')
    html = recap_resp.data.decode('utf-8')
    verifier("Vérification dynamique — route /journal/automatique HTTP 200",
             recap_resp.status_code == 200)
    verifier("Vérification dynamique — la phrase complète et le badge AUTOMATIQUE apparaissent à l'écran",
             'Nadia Verif' in html and 'AUTOMATIQUE' in html)
    verifier("Vérification dynamique — lien vers la fiche flux présent et bien formé (url_for résolu)",
             '/flux/FLUX_R05V/modifier' in html)

    resp_vide = client.get('/journal/automatique?id_societe=SOC_SANS_AUCUNE_ACTION')
    html_vide = resp_vide.data.decode('utf-8')
    verifier("Vérification dynamique — filtre société sur une société sans action = liste vide, pas d'erreur",
             resp_vide.status_code == 200 and 'Nadia Verif' not in html_vide)

    resp_soc = client.get('/journal/automatique?id_societe=SOC_R05V')
    verifier("Vérification dynamique — filtre société sur la bonne société affiche l'entrée",
             'Nadia Verif' in resp_soc.data.decode('utf-8'))

    resp_hors_periode = client.get('/journal/automatique?date_fin=2000-01-01')
    resp_large = client.get('/journal/automatique?date_debut=2020-01-01')
    verifier("Vérification dynamique — filtre période fonctionnel (hors période = absent, large = présent)",
             'Nadia Verif' not in resp_hors_periode.data.decode('utf-8')
             and 'Nadia Verif' in resp_large.data.decode('utf-8'))

    resp_technique = client.get('/journal')
    verifier("Vérification dynamique — écran technique /journal toujours HTTP 200 (non-régression)",
             resp_technique.status_code == 200)

    resp_accueil = client.get('/')
    verifier("Vérification dynamique — l'accueil (/) contient le lien vers /journal/automatique",
             resp_accueil.status_code == 200
             and '/journal/automatique' in resp_accueil.data.decode('utf-8'))

except Exception as exc:  # pragma: no cover - diagnostic seulement
    import traceback
    verifier("Vérification dynamique — import CSV + journalisation automatique de bout en bout",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R05 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       → {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
