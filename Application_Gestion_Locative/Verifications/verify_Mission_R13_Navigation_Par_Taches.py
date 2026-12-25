"""Documentation retirée de la version publique."""
import re
import sys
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

base_html = _lire('templates/base.html')

NAVIDS_ATTENDUS_APRES = [

    "societes", "biens",

    "locataires", "documents", "communications",

    "flux", "quittances", "avis", "relances", "revision", "indices",
    "rapprochement", "depenses", "regularisation", "dg",

    "compta_hub",

    "fiscal", "rentabilite", "tresorerie", "rapports",

    "conges", "contentieux", "gestionnaire", "syndic",

    "parametres",

    "controle_bascule", "couverture_reelle", "cartographie_patrimoine",
    "cartographie_graphe", "parametres_gemma", "ocr",

    "compta_socle", "compta_rappr", "compta_cat",
]
navids_presents = set(re.findall(r'data-navid="([^"]+)"', base_html))
manquants = [n for n in NAVIDS_ATTENDUS_APRES if n not in navids_presents]
verifier(
    "A1 — Les 33 data-navid attendus (7 rubriques + Vérifications avancées) "
    "sont tous présents dans base.html",
    not manquants,
    f"Manquants : {manquants}" if manquants else "",
)
verifier(
    "A2 — Au moins 33 destinations nommées (data-navid) dans la sidebar "
    "après refonte (aucune perte, plusieurs gains : communications, "
    "controle_bascule, cartographie_graphe, parametres_gemma, ocr)",
    len(navids_presents) >= 33,
    f"Trouvé {len(navids_presents)} navids : {sorted(navids_presents)}",
)

RUBRIQUES_QUOTIDIEN = [
    "biens_baux", "locataires", "argent", "comptabilite",
    "impots", "sortie", "reglages",
]
for sec in RUBRIQUES_QUOTIDIEN:
    verifier(
        f"B1.{sec} — data-sec=\"{sec}\" présent (rubrique du quotidien)",
        f'data-sec="{sec}"' in base_html,
    )
_data_sec_html = [m for m in re.findall(r'data-sec="([^"]+)"', base_html) if ' + ' not in m]
verifier(
    "B2 — Exactement 7 rubriques du quotidien + 1 mode expert = 8 data-sec "
    "au total dans le HTML (au lieu des 8 rubriques orientées couche "
    "technique d'origine, mais réorganisées par tâche métier)",
    len(_data_sec_html) == 8,
    f"Trouvé {len(_data_sec_html)} occurrences : {_data_sec_html}",
)
verifier(
    "B3 — Mode \"Vérifications avancées\" présent avec le vocabulaire exact "
    "de la Décision D1",
    'data-sec="verifications_avancees"' in base_html
    and "Vérifications avancées" in base_html,
)
verifier(
    "B4 — Mode expert visuellement distinct (classe dédiée nav-section-"
    "toggle-expert + conteneur nav-section-expert)",
    "nav-section-toggle-expert" in base_html and "nav-section-expert" in base_html,
)

match_expert = re.search(
    r'id="sec-verifications_avancees">(?P<corps>.*?)</div>\s*</div>',
    base_html, re.S,
)
corps_expert = match_expert.group('corps') if match_expert else ""
for navid, libelle in [
    ("controle_bascule", "Contrôle avant bascule"),
    ("couverture_reelle", "Suivi & diagnostic"),
    ("cartographie_patrimoine", "Cartographie patrimoine"),
    ("cartographie_graphe", "Cartographie graphe"),
    ("parametres_gemma", "Configuration IA locale"),
    ("ocr", "Analyse OCR"),
]:
    verifier(
        f"C — Vérifications avancées contient '{libelle}' (data-navid=\"{navid}\")",
        f'data-navid="{navid}"' in corps_expert,
    )

_base_html_sans_commentaires_jinja = re.sub(r'\{#.*?#\}', '', base_html, flags=re.S)
verifier(
    "D1 — Le bloc <nav class=\"daily-nav\"> n'existe plus (hors commentaires "
    "Jinja documentant la suppression)",
    '<nav class="daily-nav' not in _base_html_sans_commentaires_jinja,
)
verifier(
    "D2 — Le bloc <div class=\"usage-guide\" data-testid=\"usage-guide\"> "
    "n'existe plus",
    'data-testid="usage-guide"' not in base_html,
)
verifier(
    "D3 — La classe .daily-nav-link n'est plus définie en CSS",
    ".daily-nav-link {" not in base_html and ".daily-nav-link{" not in base_html,
)
verifier(
    "D4 — Les classes .usage-tier / .usage-tier-badge restent définies "
    "(réutilisées par les pages individuelles, non retirées)",
    ".usage-tier," in base_html or ".usage-tier " in base_html or ".usage-tier{" in base_html,
)

verifier(
    "E1 — Badge 'Suivi partiel sur certains biens' explicite (sans survol)",
    ">Suivi partiel sur certains biens</span>" in base_html,
)
verifier(
    "E2 — Badge 'Non suivi' explicite (sans survol)",
    ">Non suivi</span>" in base_html,
)
verifier(
    "E3 — Lien cliquable 'corriger' vers couverture_reelle ajouté à la macro "
    "nav_couverture_badge",
    'class="nav-coverage-fix"' in base_html
    and base_html.count('class="nav-coverage-fix"') >= 2,
)
verifier(
    "E4 — title= conservé en complément (accessibilité survol souris)",
    'title="{{ _nav_dom.get(' in base_html,
)

couverture_reelle_html = _lire('templates/couverture_reelle.html')
verifier(
    "F1 — couverture_reelle.html : titre de page 'Suivi & diagnostic'",
    "Suivi & diagnostic{% endblock %}" in couverture_reelle_html,
)
verifier(
    "F2 — base.html : libellé menu 'Suivi & diagnostic' identique (data-navlabel)",
    'data-navlabel="Suivi &amp; diagnostic"' in base_html,
)

verifier(
    "G1 — navToggleFav toujours exposé globalement (mécanisme favoris)",
    "window.navToggleFav = function" in base_html,
)
verifier(
    "G2 — Table SECTIONS JS mise à jour avec les 7 nouveaux data-sec + le mode expert",
    all(f"{sec}:" in base_html or f"{sec}: " in base_html for sec in RUBRIQUES_QUOTIDIEN)
    and "verifications_avancees:" in base_html,
)
verifier(
    "G3 — SECTIONS_EXPERT isole le mode expert de l'ouverture automatique "
    "par navigation (replié par défaut à chaque session, cf. Décision D1)",
    "SECTIONS_EXPERT" in base_html
    and "var isExpert = SECTIONS_EXPERT.indexOf(sec) !== -1;" in base_html,
)

verifier(
    "H1 — Lien 'Où est passé un ancien écran ?' présent dans la sidebar",
    "Où est passé un ancien écran ?" in base_html,
)
verifier(
    "H2 — Modale de correspondance ancien → nouveau emplacement présente "
    "avec les 7 anciennes rubriques",
    'id="navMigrationModal"' in base_html
    and all(
        ancien in base_html
        for ancien in [
            "Référentiels", "Loyers &amp; Encaissements", "Banque &amp; Dépenses",
            "Gestion locative", "Pilotage &amp; diagnostics", "Administration",
        ]
    ),
)

for endpoint in [
    "url_for('societes_liste')", "url_for('biens_liste')",
    "url_for('locataires_liste')", "url_for('documents_liste')",
    "url_for('communications_liste')", "url_for('flux_liste')",

    "url_for('comptabilite.hub_comptabilite')", "url_for('fiscal.fiscal_hub')",
    "url_for('locatif.conges_liste')", "url_for('parametres_hub')",
    "url_for('controle_bascule')", "url_for('couverture_reelle')",
    "url_for('cartographie_patrimoine')", "url_for('cartographie_graphe')",
    "url_for('parametres_gemma')", "url_for('ocr_analyser')",
]:
    verifier(f"I — {endpoint} toujours présent (route non renommée)", endpoint in base_html)

try:
    import tempfile
    tmp_dir = tempfile.mkdtemp(prefix="gl_verify_r13_")
    test_db_path = str(Path(tmp_dir) / "gestion_test.db")

    from db import core as db_core
    db_core.DB_PATH = test_db_path
    import database
    database.DB_PATH = test_db_path

    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['DISABLE_AUTO_BACKUP'] = True

    from db.schema import init_db
    init_db()

    client = app_module.app.test_client()
    resp = client.get('/')
    html = resp.data.decode('utf-8')

    verifier("J1 — GET '/' renvoie 200", resp.status_code == 200,
             f"Statut obtenu : {resp.status_code}")
    verifier("J2 — Aucun BuildError dans le rendu réel", "BuildError" not in html)
    verifier("J3 — Rendu réel : daily-nav absent", '<nav class="daily-nav' not in html)
    verifier("J4 — Rendu réel : usage-guide absent", 'data-testid="usage-guide"' not in html)
    verifier("J5 — Rendu réel : mode Vérifications avancées présent",
             'data-sec="verifications_avancees"' in html)

    start = html.index('<nav class="sidebar"')
    end = html.index('</nav>', start) + len('</nav>')
    sidebar_html = html[start:end]
    hrefs = [h for h in re.findall(r'href="([^"]+)"', sidebar_html)
             if h and h != '#' and not h.startswith('javascript')]
    echecs = []
    for href in hrefs:
        r = client.get(href)
        if r.status_code not in (200, 302):
            echecs.append((href, r.status_code))
    verifier(
        f"J6 — Les {len(hrefs)} liens de la sidebar répondent tous en 200/302 "
        "(aucune route 404/500)",
        not echecs and len(hrefs) >= 30,
        f"Échecs : {echecs}" if echecs else f"{len(hrefs)} liens testés",
    )
except Exception as exc:  # noqa: BLE001 — vérification best-effort, on rapporte l'échec
    verifier("J — Vérification dynamique (rendu réel de '/')", False, repr(exc))

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R13 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
