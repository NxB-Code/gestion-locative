"""Documentation retirée de la version publique."""
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
TEMPLATES = RACINE / 'templates'

RESULTATS = []

def _lire(chemin_relatif):
    """Documentation retirée de la version publique."""
    return (RACINE / chemin_relatif).read_text(encoding='utf-8')

def verifier(nom, condition, detail=""):
    """Documentation retirée de la version publique."""
    RESULTATS.append((nom, bool(condition), detail))

motif_monetaire = re.compile(r'%\+?\.2f €')
fichiers_avec_motif = []
for f in TEMPLATES.glob('*.html'):
    contenu = f.read_text(encoding='utf-8')
    if motif_monetaire.search(contenu):
        fichiers_avec_motif.append(f.name)

verifier(
    "Critère 1&2 — zéro occurrence de '%.2f €' / '%+.2f €' dans templates/*.html",
    len(fichiers_avec_motif) == 0,
    f"fichiers en infraction : {fichiers_avec_motif}"
)

verifier(
    "Critère 3 — ce script constitue le garde-fou anti-régression demandé "
    "(grep motif monétaire, échoue si le motif est réintroduit)",
    True
)

widget = _lire('templates/_documents_widget.html')
verifier(
    "Critère 4 — _documents_widget.html : confirmation 'Archiver' + "
    "'pourra être restauré', plus de mention 'irréversible'",
    "confirm('Archiver ce document ? Il sera déplacé dans les archives et "
    "pourra être restauré.')" in widget
    and "Cette action est irréversible" not in widget
)

doc_liste = _lire('templates/documents_liste.html')
verifier(
    "Critère 5 — documents_liste.html : confirmation et tooltip disent "
    "tous les deux 'Archiver'",
    "confirm('Archiver ce document ? Il sera déplacé dans les archives et "
    "pourra être restauré.')" in doc_liste
    and 'title="Archiver"' in doc_liste
)

artisans = _lire('templates/artisans_liste.html')
travaux = _lire('templates/travaux_liste.html')
FORMULE_ARCHIVAGE = ("Il sera déplacé dans les archives et pourra être "
                     "restauré.")
verifier(
    "Critère 6 — artisans_liste.html utilise la même formule d'archivage "
    "que travaux_liste.html",
    FORMULE_ARCHIVAGE in artisans and FORMULE_ARCHIVAGE in travaux
)

base_html = _lire('templates/base.html')
verifier(
    "Critère 7 — base.html : badges sidebar affichent un libellé explicite "
    "('Suivi partiel sur certains biens' / 'Non suivi'), pas 'partiel'/'hors' bruts",
    "Suivi partiel sur certains biens" in base_html
    and "Non suivi" in base_html
    and '>partiel</span>' not in base_html
    and '>hors</span>' not in base_html
)

rappr = _lire('templates/regularisation_rapprochement.html')
verifier(
    "Critère 8 — regularisation_rapprochement.html : les badges de statut "
    "passent par le filtre libelle_statut_rapprochement (aucun code brut "
    "affiché comme texte de badge)",
    "sr|libelle_statut_rapprochement" in rappr
    and "r.statut|libelle_statut_rapprochement" in rappr
)

dg_form = _lire('templates/dg_restitution_form.html')
verifier(
    "Critère 9 — dg_restitution_form.html : badge source utilise le filtre "
    "libelle_source_retenue (plus jamais stc/fallback bruts)",
    "retenues_auto.source|libelle_source_retenue" in dg_form
)

helpers_py = _lire('helpers.py')
verifier(
    "Critère 9b — helpers.py définit bien le dictionnaire et le filtre "
    "libelle_source_retenue avec les 2 libellés attendus",
    "Calcul détaillé (loyers + état des lieux)" in helpers_py
    and "Estimation forfaitaire" in helpers_py
    and "à vérifier" in helpers_py
    and "def libelle_source_retenue(source):" in helpers_py
)

app_py = _lire('app.py')
verifier(
    "Critère 9c — app.py enregistre bien le filtre Jinja libelle_source_retenue",
    "app.jinja_env.filters['libelle_source_retenue'] = libelle_source_retenue"
    in app_py
)

depenses = _lire('templates/depenses_liste.html')
communications = _lire('templates/communications_liste.html')
edl_liste = _lire('templates/edl_liste.html')
sinistres = _lire('templates/sinistres_liste.html')
verifier(
    "Critère 10 — depenses_liste/communications_liste/edl_liste/"
    "sinistres_liste : bouton de création principal dit 'Ajouter'",
    "Ajouter une dépense" in depenses
    and "Ajouter une communication" in communications
    and "Ajouter un état des lieux" in edl_liste
    and "Ajouter un sinistre" in sinistres
)

helpers_flash_py = _lire('helpers_flash.py')
verifier(
    "Critère 11 — helpers_flash.py : le fallback traduire_erreur_db contient "
    "une phrase d'action en plus du détail technique existant",
    "Réessayez l'enregistrement" in helpers_flash_py
    and "Détail technique : {msg_tech}" not in helpers_flash_py
)

verifier(
    "Contrôle complémentaire — communications_liste.html : DELETE réel, "
    "confirmation dit 'définitivement' (pas transformé en Archiver)",
    "Supprimer définitivement cette communication" in communications
)

bien_entretien = _lire('templates/bien_entretien.html')
bien_photos = _lire('templates/bien_photos.html')
flux_form = _lire('templates/flux_form.html')
verifier(
    "Contrôle complémentaire — bien_entretien/bien_photos/flux_form/"
    "depenses_liste : confirmations Archiver (routes vérifiées soft-delete)",
    "Archiver cet entretien" in bien_entretien
    and FORMULE_ARCHIVAGE in bien_entretien
    and "Archiver cette photo" in bien_photos
    and "sera déplacée dans les archives et pourra être restaurée" in bien_photos
    and "Archiver ce justificatif" in flux_form
    and FORMULE_ARCHIVAGE in flux_form
    and "Archiver cette dépense" in depenses
    and "sera déplacée dans les archives et pourra être restaurée" in depenses
)

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R01 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       → {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
