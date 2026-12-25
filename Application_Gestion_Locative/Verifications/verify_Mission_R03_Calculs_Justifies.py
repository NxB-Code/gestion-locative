"""Documentation retirée de la version publique."""
import sys
import io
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

macro = _lire('templates/_macros_calcul.html')
verifier("Macro badge_calcule définie avec les paramètres attendus",
         "macro badge_calcule(id_unique, libelle=" in macro
         and "estimation=false" in macro)
verifier("Macro : deux variantes visuelles (calcul réel / estimation)",
         "bg-warning text-dark" in macro and "bg-light text-dark border" in macro)
verifier("Macro : aucun calcul en Jinja (pas de logique arithmétique dans le détail)",
         "{% for ligne in lignes %}" in macro and "{{ ligne }}" in macro)

templates_attendus = [
    'templates/alertes.html',
    'templates/tresorerie.html',
    'templates/rapprochement.html',
    'templates/regularisation_form.html',
    'templates/regularisation_guide.html',
    'templates/dg_restitution_form.html',
]
for tpl_path in templates_attendus:
    contenu = _lire(tpl_path)
    verifier(f"{tpl_path} — importe la macro _macros_calcul.html",
             'import "_macros_calcul.html" as calc' in contenu)

alertes_tpl = _lire('templates/alertes.html')
verifier("alertes.html — badge sur le score de santé avec anomalies détaillées",
         "score_sante.anomalies" in alertes_tpl and "penalite_totale" in alertes_tpl)
verifier("alertes.html — formule affichée conforme à la mission",
         "Score = 100" in alertes_tpl and "somme des pénalités" in alertes_tpl)
dashboard_py = _lire('routes/dashboard.py')
verifier("routes/dashboard.py — score_sante (complet, avec anomalies) transmis au template",
         "score_sante=score_sante" in dashboard_py)

tresorerie_tpl = _lire('templates/tresorerie.html')
verifier("tresorerie.html — badge sur le montant Projeté avec nb_locataires",
         "baux_echeance_proche" in tresorerie_tpl and "nb_locataires" in tresorerie_tpl)
verifier("tresorerie.html — signalement visuel distinct si bail à échéance (estimation)",
         "estimation=(echeances | length > 0)" in tresorerie_tpl)
ops_py = _lire('db/operations.py')
rapports_py = _lire('db/rapports_gestion.py')
verifier("db/rapports_gestion.py — baux_echeance_proche exposé sans changer le calcul de projete",
         "baux_echeance_proche" in rapports_py
         and "projete += (loc['loyer'] or 0) + (loc['charges_bail'] or 0)" in rapports_py)

rappr_tpl = _lire('templates/rapprochement.html')
verifier("rapprochement.html — badge sur le score de confiance des lignes rapprochées",
         "explication_methode_rapprochement" in rappr_tpl)
verifier("rapprochement.html — le modal Suggestions affiche déjà le champ raison calculé",
         "(s.raison || '')" in rappr_tpl)
helpers_py = _lire('helpers.py')
verifier("helpers.py — mapping statut → phrase sans dupliquer le scoring (table statique)",
         "EXPLICATION_METHODE_RAPPROCHEMENT" in helpers_py
         and "def explication_methode_rapprochement" in helpers_py)
verifier("helpers.py — filtre repli explicite 'détail indisponible' (pas de badge vide)",
         "return 'détail indisponible'" in helpers_py)
app_py = _lire('app.py')
verifier("app.py — filtre explication_methode_rapprochement enregistré",
         "app.jinja_env.filters['explication_methode_rapprochement']" in app_py)

reg_form_tpl = _lire('templates/regularisation_form.html')
verifier("regularisation_form.html — badge sur Charges appelées avec détail des flux",
         "ch_appelees_badge" in reg_form_tpl and "charges_pre_detail" in reg_form_tpl)
verifier("regularisation_form.html — badge 'modifié manuellement' non bloquant",
         "majBadgeModifieManuellement" in reg_form_tpl
         and "ch_appelees_modifie" in reg_form_tpl)
reg_guide_tpl = _lire('templates/regularisation_guide.html')
verifier("regularisation_guide.html — badge sur Charges réelles avec détail par poste",
         "charges_reelles_detail" in reg_guide_tpl and "estimation=true" in reg_guide_tpl)
loyers_py = _lire('db/loyers.py')
verifier("db/loyers.py — detail_charges_appelees ajouté sans modifier calcul_charges_appelees",
         "def detail_charges_appelees(id_locataire, annee):" in loyers_py
         and "def calcul_charges_appelees(id_locataire, annee):" in loyers_py)
verifier("db/loyers.py — charges_reelles_detail exposé sans changer charges_reelles_calc",
         "charges_reelles_detail" in loyers_py
         and "charges_reelles_calc = sum(cat_map.values()) if cat_map else 0" in loyers_py)
regul_routes_py = _lire('routes/locatif/regularisations.py')
verifier("routes/locatif/regularisations.py — route charges_auto enrichie (detail en plus)",
         "'detail': detail" in regul_routes_py or 'detail=detail_charges_appelees' in regul_routes_py
         or "detail_charges_appelees(id_loc, annee)" in regul_routes_py)

dg_tpl = _lire('templates/dg_restitution_form.html')
verifier("dg_restitution_form.html — badge commun remplace le badge brut retenues_auto.source",
         'class="badge bg-secondary ms-1">{{ retenues_auto.source|libelle_source_retenue' not in dg_tpl)
verifier("dg_restitution_form.html — libellés métier stc/fallback utilisés (via filtre)",
         "libelle_source_retenue" in dg_tpl and "est_fallback" in dg_tpl)
verifier("dg_restitution_form.html — détail du forfait 50 €/dégradation en mode estimation",
         "nb_degradations_nouvelles" in dg_tpl and "forfaitaire" in dg_tpl)
verifier("db/operations.py — nb_degradations_nouvelles exposé sans changer retenue_degradations",
         "'nb_degradations_nouvelles': nb_nouv_stc" in ops_py
         and "'nb_degradations_nouvelles': nb_nouv" in ops_py
         and "retenue_degradations = nb_nouv * 5000  # 50€ forfaitaire par dégradation" in ops_py)

occurrences_brutes = [
    ligne for ligne in dg_tpl.splitlines()
    if 'retenues_auto.source' in ligne and 'libelle_source_retenue' not in ligne
    and '==' not in ligne
]
verifier("Grep de contrôle — retenues_auto.source n'est plus affiché en brut",
         len(occurrences_brutes) == 0,
         f"occurrences suspectes : {occurrences_brutes}")

verifier("_macros_calcul.html — repli explicite 'Détail indisponible' si lignes vide",
         "Détail indisponible" in macro)

try:
    import app as _app  # noqa: E402

    env = _app.app.jinja_env
    for tpl_name in [
        '_macros_calcul.html', 'alertes.html', 'tresorerie.html',
        'rapprochement.html', 'regularisation_form.html',
        'regularisation_guide.html', 'dg_restitution_form.html',
    ]:
        env.get_template(tpl_name)
    verifier("Compilation Jinja des 7 templates (syntaxe macro incluse)", True)
except Exception as exc:  # pragma: no cover - diagnostic seulement
    verifier("Compilation Jinja des 7 templates (syntaxe macro incluse)", False, str(exc))

try:
    import app as _app  # noqa: E402

    env = _app.app.jinja_env
    tpl = env.get_template('dg_restitution_form.html')
    retenues_fallback = {
        'dg_initial': 100000, 'retenue_loyers': 20000, 'retenue_degradations': 10000,
        'retenue_nettoyage': 0, 'retenue_autres': 0, 'total_retenues': 30000,
        'montant_restitue': 70000, 'avertissement_edl': 'test',
        'degradations_detail': [], 'nb_degradations_nouvelles': 2, 'source': 'fallback',
    }
    loc = {'identite_complete': 'Test', 'email_contact': '', 'adresse_complete': '1 rue X',
           'date_entree_bail': '2020-01-01', 'date_expiration_bail': '2024-06-30',
           'depot_garantie': 100000, 'id_locataire': 'loc-test'}
    with _app.app.test_request_context():
        html = tpl.render(loc=loc, retenues_auto=retenues_fallback, timeline=None, today_iso='2024-07-01')
    verifier("Rendu réel dg_restitution_form.html mode fallback — libellé + détail forfait",
             "Estimation forfaitaire" in html
             and "2 dégradation(s) nouvelle(s)" in html
             and "50,00" in html)
except Exception as exc:  # pragma: no cover
    verifier("Rendu réel dg_restitution_form.html mode fallback — libellé + détail forfait",
             False, str(exc))

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R03 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       → {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
