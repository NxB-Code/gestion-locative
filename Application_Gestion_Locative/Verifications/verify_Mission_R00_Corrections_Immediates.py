"""Documentation retirée de la version publique."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

RESULTATS = []

def _lire(chemin_relatif):
    """Documentation retirée de la version publique."""
    return (RACINE / chemin_relatif).read_text(encoding='utf-8')

def verifier(nom, condition, detail=""):
    """Documentation retirée de la version publique."""
    RESULTATS.append((nom, bool(condition), detail))

sg = _lire('templates/saisie_guidee.html')
cb = _lire('services/controle_bascule.py')
verifier("Bug 1a — plus de parsing de parenthèse dans saisie_guidee.html",
         "split('('" not in sg,
         "l'ancien data-societe par parsing de texte doit avoir disparu")
verifier("Bug 1b — data-societe pointe sur l'identifiant structuré",
         sg.count('data-societe="{{ a.id_societe or \'\' }}"') == 2,
         "attendu sur les sections P0 et P1")
verifier("Bug 1c — comparaison JS exacte (===) au lieu de indexOf",
         "=== societe" in sg and "indexOf(societe)" not in sg)
verifier("Bug 1d — id_societe injecté dans les actions agrégées",
         cb.count('"id_societe": s.get("id_societe")') == 1
         and cb.count('"id_societe": b.get("id_societe")') >= 1)

vgf = _lire('templates/versement_gestionnaire_form.html')
verifier("Bug 2 — endpoint pluriel gestionnaires_ajouter",
         "url_for('gestionnaires.gestionnaires_ajouter')" in vgf
         and "gestionnaires.gestionnaire_ajouter'" not in vgf)

rap = _lire('routes/rapprochement.py')
verifier("Bug 3 — clause else avec message clair sur la boucle d'encodages",
         "encodage non reconnu" in rap,
         "note : latin-1 décode toute séquence d'octets, la clause est un "
         "garde défensif si la liste d'encodages évolue")

rh = _lire('templates/revision_historique.html')
verifier("Bug 4 — hausse en vert, baisse en rouge (convention majoritaire)",
         "variation_pct'] > 0 %}text-success" in rh
         and "variation_pct'] > 0 %}text-danger" not in rh)

avis_py = _lire('routes/locatif/avis.py')
avis_tpl = _lire('templates/avis_apercu.html')
verifier("Bug 5a — fonction unique _calculer_date_limite définie",
         "def _calculer_date_limite(mois):" in avis_py)
verifier("Bug 5b — utilisée par email + aperçu + PDF (3 appels)",
         avis_py.count("_calculer_date_limite(mois)") >= 3)
verifier("Bug 5c — template : plus de date figée '1er {{ mois_label }}'",
         "le {{ date_limite }}" in avis_tpl
         and "le 1er {{ mois_label }}" not in avis_tpl)

ctx = _lire('routes/locatif/contentieux.py')
verifier("Bug 6 — contentieux_liste calcule score_risque par dossier",
         "c['score_risque'] = get_score_risque_locataire(c['id_locataire'])" in ctx)

reg = _lire('templates/regularisation_liste.html')
verifier("Bug 7 — la variable annee (transmise par la route) est utilisée",
         "annee_selectionnee" not in reg
         and reg.count("'annee': annee}") == 2)

ges = _lire('db/gestion.py')
verifier("Bug 8a — type 'Ouverture du dossier' déclaré",
         "'Ouverture du dossier'," in ges)
verifier("Bug 8b — l'ouverture manuelle n'est plus journalisée en relance",
         "ajouter_action_contentieux(id_c, 'Ouverture du dossier'" in ctx
         and "ajouter_action_contentieux(id_c, 'Relance email envoyée'" not in ctx)

wdg = _lire('templates/_documents_widget.html')
verifier("Bug 9 — le widget teste chemin_fichier_absolu et route niveau 3",
         "chemin_fichier_absolu" in wdg
         and "documents.documents_telecharger_niveau3" in wdg)

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R00 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       → {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
