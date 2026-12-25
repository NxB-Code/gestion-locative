"""Documentation retirée de la version publique."""
from pathlib import Path

SEUIL_LIGNES = 3500
RACINE = Path(__file__).resolve().parent.parent
DOSSIERS_SCANNES = ["db", "routes", "services", "templates"]

EXCEPTIONS_TOLEREES = {
    "services/ia/gemma_import_client.py": (
        "Zone IA en stabilisation continue (audit SESSION-199, REFUS decoupage : "
        "ROI negatif, 17 sessions IA sur 30j). Mesure au moment T : 3906 lignes."
    ),
    "db/alertes.py": (
        "Depassement constate le 2026-06-12 lors de la scission #12b de db/core.py "
        "(3275 lignes au 2026-04-27 -> 3605 apres les vagues alertes P5/B6-B8). "
        "Candidat prioritaire a la prochaine scission ; exception toleree en "
        "attendant une mission de decoupage dediee. Mesure au moment T : 3605 lignes."
    ),
    "db/schema.py": (
        "Depassement constate le 2026-07-03 : les migrations additives idempotentes "
        "du plan de refonte (R04 taux TVA/motif cloture/EDL, R05 journal, R06 "
        "rapports d'import, R07 automatisation) l'ont fait franchir le seuil malgre "
        "deux condensations de commentaires (R02, R05). Les missions restantes "
        "(R08-R18) ajouteront d'autres migrations : exception toleree plutot que "
        "de degrader la lisibilite a chaque lot. Candidat a une scission "
        "schema/migrations dediee apres la refonte. Mesure au moment T : 3511 lignes."
    ),
    "db/loyers.py": (
        "Depassement constate le 2026-07-27 lors du lot « ecritures non gardees » : "
        "trois gardes ajoutees sur le chemin d'ecriture des regularisations "
        "(identifiant hors convention, locataire inconnu, annee illisible en base), "
        "chacune fermant une erreur 500 qui emportait le lot entier -- la "
        "transaction est unique, donc une ligne fautive annulait les lignes saines "
        "deja ecrites. Les commentaires ont deja ete condenses DEUX fois pour tenir "
        "le seuil (3524 -> 3496), et le depassement restant vient du code, pas de la "
        "prose : continuer a raboter degraderait la tracabilite de deux regressions "
        "qui ont coute un tour de revue chacune. Candidat a une scission "
        "loyers/regularisations, sur le modele de la scission db/fiscal du 26/07. "
        "Mesure au moment T : 3504 lignes."
    ),
    "db/fiscal.py": (
        "Depassement constate le 2026-07-18 : les trois trains fiscaux du jour "
        "(assiette part loyer v2 micro/IR-repli, arrondi demi-haut partage "
        "TVA/CRL + plancher negatifs, reliquat 39 C avec re-deroule live) l'ont "
        "fait franchir le seuil — chaque ajout est documente et verrouille par "
        "tests centime. Candidat PRIORITAIRE a une scission dediee (moteurs "
        "2044/2072 vs v2 vs TVA/CRL vs amortissements/39C), sur le modele de la "
        "scission documents_import du 17/07 ; exception toleree en attendant "
        "cette mission. Mesure au moment T : 3804 lignes."
    ),
    "routes/flux.py": (
        "Depassement constate le 2026-12-06 : EC-1c 3394 + apport FONC-1b +185 "
        "(quittances), accord du pilote du 06/12 ; candidat a une scission apres "
        "la 1.0 (renvoi R-FLUX-SCISSION). Mesure au moment T : 3579 lignes."
    ),
}

def test_aucun_module_ne_depasse_le_seuil_de_taille():
    """Documentation retirée de la version publique."""
    violations = []
    for dossier in DOSSIERS_SCANNES:
        dossier_path = RACINE / dossier
        if not dossier_path.exists():
            continue
        for ext in ("*.py", "*.html"):
            for path in dossier_path.rglob(ext):
                rel = path.relative_to(RACINE).as_posix()
                with path.open(encoding="utf-8") as f:
                    n_lignes = sum(1 for _ in f)
                if n_lignes > SEUIL_LIGNES and rel not in EXCEPTIONS_TOLEREES:
                    violations.append(
                        f"  {rel}: {n_lignes} lignes (seuil {SEUIL_LIGNES})"
                    )
    if violations:
        msg = (
            f"Modules au-dessus du seuil ({SEUIL_LIGNES} lignes) non documentes :\n"
            + "\n".join(violations)
            + "\n\nOptions :\n"
            + "  1. Decouper le module en plusieurs fichiers plus petits.\n"
            + "  2. Si le module est legitimement gros, ajouter son chemin relatif\n"
            + "     a EXCEPTIONS_TOLEREES dans ce fichier avec une justification.\n"
            + "\nVoir audit SESSION-199 (Audits/Audit_2026-04-27_Capacite_Evolution.md)"
            + " pour la doctrine."
        )
        assert False, msg
