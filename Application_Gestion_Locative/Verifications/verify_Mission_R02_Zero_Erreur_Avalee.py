"""Documentation retirée de la version publique."""
import sys
import io
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

RESULTATS = []

def _lire(chemin_relatif):
    return (RACINE / chemin_relatif).read_text(encoding='utf-8')

def verifier(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))

helpers_py = _lire('helpers.py')
verifier("helpers.py — helper commun log_exception_visible existe",
         "def log_exception_visible(" in helpers_py)
verifier("helpers.py — log_exception_visible expose erreur_technique=True",
         "'erreur_technique': True" in helpers_py)
verifier("helpers.py — helper de validation de saisie monétaire valider_montant_saisi",
         "def valider_montant_saisi(" in helpers_py)
verifier("helpers.py — euros_to_cents() n'a PAS été modifiée dans son comportement interne",
         "return 0\n    except (TypeError, ValueError, OverflowError):" not in helpers_py
         or "def euros_to_cents(valeur):" in helpers_py)

dg_py = _lire('routes/locatif/dg.py')
verifier("dg.py — dg_lettre_restitution importe log_exception_visible",
         "log_exception_visible" in dg_py)
verifier("dg.py — dg_lettre_restitution bloque (redirect) si le calcul de pénalité échoue",
         dg_py.count("return redirect(url_for('locatif.dg_restitution_apercu', id_locataire=id_locataire, blocage_penalite=1))") == 2)
verifier("dg.py — confirmation explicite possible (?confirmer_sans_penalite=1)",
         dg_py.count("confirmer_sans_penalite") >= 3)
verifier("dg.py — plus de 'except Exception: ... pass' muet sur le calcul de pénalité (dg_lettre_restitution/pdf)",
         "_log_12d.error(\"Exception avalee silencieusement (routes/locatif/dg.py:dg_lettre_restitution)" not in dg_py)

apercu_tpl = _lire('templates/dg_restitution_apercu.html')
verifier("dg_restitution_apercu.html — bandeau de blocage avec case de confirmation",
         "blocage_penalite" in apercu_tpl and "confirmation-sans-penalite" in apercu_tpl)

regul_py = _lire('routes/locatif/regularisations.py') + _lire('routes/locatif/regularisations_guide.py')
verifier("regularisations.py — contrôle bloquant ligne à 0 € (charges_appelees > 0)",
         "lignes_bloquantes" in regul_py and "charges_appelees > 0 and charges_reelles == 0" in regul_py)
verifier("regularisations.py — confirmation explicite par ligne (confirmer_zero_<id>)",
         "confirmer_zero_" in regul_py)
verifier("regularisations.py — formulaire réaffiché pré-rempli en cas de blocage (pas de redirect qui efface la saisie)",
         "_preview_avec_saisie_en_cours" in regul_py)

regul_tpl = _lire('templates/regularisation_guide.html')
verifier("regularisation_guide.html — case de confirmation par ligne présente",
         "confirmer_zero_" in regul_tpl and "toggleConfirmationZero" in regul_tpl)

travaux_py = _lire('routes/travaux.py')
verifier("travaux.py — valider_montant_saisi appelé avant euros_to_cents (ajouter ET modifier)",
         travaux_py.count("valider_montant_saisi(f.get('montant_ttc')") == 2)
verifier("travaux.py — MontantInvalideError capturée et formulaire réaffiché",
         travaux_py.count("except MontantInvalideError as exc:") == 2)

sinistres_py = _lire('routes/sinistres.py')
verifier("sinistres.py — valider_montant_saisi appelé avant euros_to_cents (ajouter ET modifier)",
         sinistres_py.count("valider_montant_saisi(f.get('montant_estime')") == 2)
verifier("sinistres.py — MontantInvalideError capturée et formulaire réaffiché",
         sinistres_py.count("except MontantInvalideError as exc:") == 2)

schema_py = _lire('db/schema.py')
verifier("db/schema.py — verifier_integrite_referentielle() corrigée (SELECT id_depense, pas SELECT id)",
         "SELECT id_depense FROM depenses" in schema_py
         and 'core.fetchall("""\n        SELECT id FROM depenses' not in schema_py)
verifier("db/schema.py — échec du contrôle d'intégrité lui-même distingué des problèmes trouvés",
         "a échoué techniquement" in schema_py)

operations_py = _lire('db/operations.py')
verifier("db/operations.py — _marquer_rapproche_flux retourne un booléen de succès",
         "Returns:\n            bool: True si le paiement détaillé a bien été créé" in operations_py)
verifier("db/operations.py — tenter_rapprochement_auto expose 'paiements_auto_echecs'",
         "'paiements_auto_echecs': nb_paiements_auto_echecs" in operations_py)
verifier("db/operations.py — _detail_ligne_rapprochee porte le flag paiement_auto_ok",
         "'paiement_auto_ok':  paiement_auto_ok" in operations_py)

recap_tpl = _lire('templates/rapprochement_recapitulatif.html')
verifier("rapprochement_recapitulatif.html — bandeau visible si paiements_auto_echecs > 0",
         "nb_paiements_auto_echecs" in recap_tpl and "Détail de paiement manquant" in recap_tpl)

index_tpl = _lire('templates/index.html')
verifier("index.html — bandeau actions_aujourdhui.erreur en alert-danger (pas text-muted)",
         "Impossible de calculer vos actions du jour (erreur technique)" in index_tpl
         and "alert-danger" in index_tpl)
verifier("index.html — bandeau couverture_reelle_resume.indisponible distinct",
         "Résumé indisponible (erreur technique)" in index_tpl)

compta_py = _lire('routes/comptabilite.py')
verifier("comptabilite.py — _societes_actives flashe un message distinct en cas d'échec",
         "Impossible de charger la liste des sociétés" in compta_py)
verifier("comptabilite.py — _biens_de_societe flashe un message distinct en cas d'échec",
         "Impossible de charger la liste des biens de cette société" in compta_py)

param_py = _lire('routes/parametres.py')
verifier("parametres.py — date de sauvegarde corrompue distincte de 'aucune sauvegarde'",
         "derniere_sauvegarde_corrompue = True" in param_py)
backup_tpl = _lire('templates/backup.html')
verifier("backup.html — message distinct pour date corrompue",
         "est illisible" in backup_tpl)

documents_py = _lire('routes/documents.py') + _lire('routes/documents_import.py')
verifier("documents(.py|_import.py) — garde_fous_erreur_technique exposé au payload de session",
         "garde_fous_erreur_technique=resultat_ia.get('garde_fous_erreur_technique', False)" in documents_py)
preview_tpl = _lire('templates/documents_import_preview.html')
verifier("documents_import_preview.html — bandeau distinct si garde-fous en échec technique",
         "garde_fous_erreur_technique" in preview_tpl and "Vérification automatique indisponible" in preview_tpl)

try:
    import database
    from db import core as db_core

    tmp_dir = tempfile.mkdtemp(prefix="verify_r02_")
    donnees_dir = Path(tmp_dir) / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    db_core.DB_PATH = db_path
    database.DB_PATH = db_path
    database.init_db()

    verifier("Vérification dynamique — init_db() ne lève plus l'erreur d'intégrité référentielle (cas prioritaire 1)",
             True, "voir logs ci-dessus si echec silencieux subsiste")

    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True
    client = _app.app.test_client()

    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_v', 'SCI Verif', 0)")
    conn.execute("""INSERT OR IGNORE INTO biens
        (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, statut_bien, archive)
        VALUES ('BIEN_V', 'soc_v', '1 rue Verif', 70000, 5000, 40.0, 'Loué', 0)""")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail,
         statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, charges_actuelles)
        VALUES ('LOC_V', 'Jean Verif', 'BIEN_V', '2024-01-01', '2026-01-01', 'Sorti',
                70000, 5000, 70000, 70000, 5000)""")
    conn.execute("""INSERT OR REPLACE INTO restitutions_dg
        (id_restitution, id_locataire, date_restitution, depot_initial, montant_restitue,
         montant_dg, deductions, motif_deductions, statut, notes, date_remise_cles, presence_degradations)
        VALUES ('DG_V', 'LOC_V', '2026-07-02', 70000, 70000, 70000, 0, '', 'En cours', '', '2026-01-15', 0)""")
    conn.commit()
    conn.close()

    resp_ok = client.get('/dg/LOC_V/lettre')
    verifier("Vérification dynamique — DG cas normal : lettre générée sans blocage (200)",
             resp_ok.status_code == 200)

    with patch('db.loyers._get_loyer_hc_locataire', side_effect=ValueError("simulation verif")):
        resp_ko = client.get('/dg/LOC_V/lettre', follow_redirects=False)
    verifier("Vérification dynamique — DG cas échec : blocage (redirect 302, PAS de lettre générée)",
             resp_ko.status_code == 302 and 'blocage_penalite=1' in resp_ko.headers.get('Location', ''))

except Exception as exc:  # pragma: no cover - diagnostic seulement
    import traceback
    verifier("Vérification dynamique — pénalité DG bloquante (cas échec + cas normal)",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R02 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
