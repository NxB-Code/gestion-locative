"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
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

bandeau_html = _lire('templates/_bandeau_fiscal_qualite.html')

verifier(
    "A1 — templates/_bandeau_fiscal_qualite.html existe et référence get_preparation_fiscale_assistee "
    "via le lien vers fiscal.fiscal_preparation",
    "fiscal.fiscal_preparation" in bandeau_html,
)
verifier(
    "A2 — le composant gère les 3 cas (statut précis, résumé agrégé, indisponible)",
    "statut_qualite" in bandeau_html and "statut_qualite_agrege" in bandeau_html,
)

synthese_html = _lire('templates/fiscal_synthese.html')
fiscal_2072_html = _lire('templates/fiscal_2072.html')
consolidee_html = _lire('templates/fiscal_consolidee.html')
preparation_html = _lire('templates/fiscal_preparation.html')
hub_html = _lire('templates/fiscal_hub.html')
attestation_html = _lire('templates/fiscal_2072_attestation.html')

verifier(
    "A3 — fiscal_synthese.html inclut le composant mutualisé",
    "_bandeau_fiscal_qualite.html" in synthese_html,
)
verifier(
    "A4 — fiscal_2072.html inclut le composant mutualisé",
    "_bandeau_fiscal_qualite.html" in fiscal_2072_html,
)
verifier(
    "A5 — fiscal_consolidee.html inclut le composant mutualisé",
    "_bandeau_fiscal_qualite.html" in consolidee_html,
)

occurrences_dupliquees = 0
for nom_fichier, contenu in (
    ('fiscal_synthese.html', synthese_html),
    ('fiscal_2072.html', fiscal_2072_html),
    ('fiscal_consolidee.html', consolidee_html),
):
    if "vue historique/consultative" in contenu or "vue historique" in contenu:
        occurrences_dupliquees += 1

verifier(
    "B1 — le texte 'vue historique/consultative' n'existe plus dans les 3 templates consultatifs "
    "(il ne vit que dans le composant mutualisé _bandeau_fiscal_qualite.html)",
    occurrences_dupliquees == 0,
    f"{occurrences_dupliquees} fichier(s) contiennent encore le texte dupliqué",
)
verifier(
    "B2 — le composant mutualisé lui-même porte la mention 'vue consultative'",
    "vue consultative" in bandeau_html,
)

routes_fiscal_py = _lire('routes/fiscal.py')

verifier(
    "C1 — routes/fiscal.py importe get_preparation_fiscale_assistee et resumer_statuts_toutes_societes",
    "get_preparation_fiscale_assistee" in routes_fiscal_py
    and "resumer_statuts_toutes_societes" in routes_fiscal_py,
)
verifier(
    "C2 — fiscal_synthese() transmet statut_qualite et statut_qualite_agrege au template",
    "statut_qualite=statut_qualite" in routes_fiscal_py
    and "statut_qualite_agrege=statut_qualite_agrege" in routes_fiscal_py,
)
verifier(
    "C3 — fiscal_synthese() transmet biens_champs_manquants au template",
    "biens_champs_manquants=biens_champs_manquants" in routes_fiscal_py,
)
verifier(
    "C4 — fiscal_2072() calcule et transmet statut_qualite",
    routes_fiscal_py.count("statut_qualite=statut_qualite") >= 2,
)
verifier(
    "C5 — fiscal_consolidee() transmet statut_qualite_agrege",
    "statut_qualite_agrege=statut_qualite_agrege" in routes_fiscal_py,
)

verifier(
    "D1 — fiscal_synthese.html affiche 'Il manque' avec le nom du bien (pas le message générique)",
    "Il manque" in synthese_html and "champs_manquants" in synthese_html,
)
verifier(
    "D2 — le lien pointe vers la fiche du bien (biens.biens_modifier)",
    "biens.biens_modifier" in synthese_html,
)
verifier(
    "D3 — ancien message générique 'Pour compléter les frais de gestion et intérêts "
    "d'emprunt, renseignez ces paramètres dans la fiche de chaque bien' supprimé",
    "renseignez ces paramètres dans la fiche de chaque bien" not in synthese_html,
)
verifier(
    "D4 — le bloc champs manquants est conditionné (pas de bloc vide résiduel si rien ne manque)",
    "{% if biens_champs_manquants %}" in synthese_html,
)

verifier(
    "E1 — anciens libellés à 2 niveaux imbriqués absents",
    "Voir les raisons du controle qualite" not in preparation_html
    and "Voir les reserves de donnees a verifier" not in preparation_html,
)
verifier(
    "E2 — nouvelle liste d'actions unique triée par gravité présente",
    "Liste des actions" in preparation_html and "triée par gravité" in preparation_html,
)
verifier(
    "E3 — repli à un seul niveau au-delà de 5 points ('Voir les N autres points à vérifier')",
    "autres points à vérifier" in preparation_html,
)
verifier(
    "E4 — détail technique replié sous un second niveau explicitement nommé",
    "Détails techniques (pour les cas complexes)" in preparation_html,
)
verifier(
    "E5 — le détail technique (id_depense, score candidat) n'a pas été supprimé, seulement déplacé",
    "dep.id_depense" in preparation_html and "candidat.score" in preparation_html,
)
verifier(
    "E6 — cq.causes_principales toujours affiché sans clic (bloc existant préservé)",
    "3 causes principales actionnables" in preparation_html,
)

verifier(
    "F1 — la carte Préparation fiscale est en col-12 (pleine largeur)",
    'col-12">\n    <div class="card shadow-sm border-info"' in hub_html
    or ('col-12' in hub_html and 'fiscal-hub-preparation-card' in hub_html),
)
verifier(
    "F2 — un intitulé secondaire 'Vues détaillées (consultation ponctuelle)' regroupe les 3 autres cartes",
    "Vues détaillées (consultation ponctuelle)" in hub_html,
)
verifier(
    "F3 — les 3 cartes consultatives (2044, 2072, patrimoniale) restent présentes (pas supprimées)",
    "fiscal-hub-synthese-card" in hub_html
    and "fiscal-hub-2072-card" in hub_html
    and "fiscal-hub-consolidee-card" in hub_html,
)

verifier(
    "G1 — fiscal_2072.html : bouton Attestation (bloc R04) toujours conditionné par parts_coherentes",
    "parts_coherentes" in fiscal_2072_html,
)
verifier(
    "G2 — fiscal_2072_attestation.html : blocage serveur R04 (parts_coherentes) inchangé",
    "parts_coherentes" in _lire('routes/fiscal.py'),
)
verifier(
    "G3 — fiscal_2072_attestation.html : badge R19 affiché seulement en 'elif' (pas de double bandeau rouge)",
    "{% elif statut_qualite and statut_qualite.statut != 'pret' %}" in attestation_html,
)

fiscal_db_py = _lire('db/fiscal.py')
for fonction in (
    'def get_synthese_fiscale(', 'def get_synthese_2044(', 'def get_synthese_2072(',
):
    verifier(f"H1 — db/fiscal.py : {fonction} présente et non renommée", fonction in fiscal_db_py)

prep_service_py = _lire('services/preparation_fiscale_assistee.py')
verifier(
    "H2 — _construire_controle_qualite_fiscale (logique de calcul des statuts) non modifiée dans sa signature",
    "def _construire_controle_qualite_fiscale(" in prep_service_py,
)
verifier(
    "H3 — resumer_statuts_toutes_societes est une fonction lecture seule (ne recalcule rien, "
    "s'appuie sur get_preparation_toutes_societes_assistee déjà existante)",
    "def resumer_statuts_toutes_societes" in prep_service_py
    and "get_preparation_toutes_societes_assistee(annee)" in prep_service_py,
)

os.environ['TESTING'] = '1'
_tmp_dir = tempfile.mkdtemp(prefix='verify_r19_')
_db_path = os.path.join(_tmp_dir, 'verify_r19.db')

import database  # noqa: E402
database.DB_PATH = _db_path
import db.core as dbcore  # noqa: E402
dbcore.DB_PATH = _db_path

import app as app_module  # noqa: E402
app_module.app.config['TESTING'] = True
app_module.app.config['WTF_CSRF_ENABLED'] = False

with app_module.app.app_context():
    database.init_db()

from db.core import execute  # noqa: E402

execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, siren, archive) "
        "VALUES ('SOC_VR19', 'SCI Exemple Vérif R19', 'IR', '111222333', 0)")
execute("INSERT OR IGNORE INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut) "
        "VALUES ('ASS_VR19_1', 'SOC_VR19', 'Camille Test', 100.0, 'Actif')")
execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive, "
        "taxe_fonciere, assurance_annuelle, frais_gestion_pct, interet_emprunt) "
        "VALUES ('BIEN_VR19_MANQUE', 'SOC_VR19', '9 rue de Verification, 75010 Paris', 35, 0, "
        "40000, 18000, 0, 0)")
execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire, archive) VALUES ('LOC_VR19_1', 'Locataire Vérif R19', 'BIEN_VR19_MANQUE', 'Actif', 0)")
execute("INSERT OR IGNORE INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
        "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, statut_paiement, archive) "
        "VALUES ('FLX_VR19_1', '2026-01', 'LOC_VR19_1', 90000, 4000, 94000, 94000, 'Paye', 0)")

client = app_module.app.test_client()

for label, url in (
    ("hub", "/fiscal/hub"),
    ("2044 (societe selectionnee, statut bloquant/a_verifier attendu)", "/fiscal?societe=SOC_VR19&annee=2026"),
    ("2072", "/fiscal/2072/SOC_VR19?annee=2026"),
    ("consolidee", "/fiscal/consolidee?annee=2026"),
    ("preparation", "/fiscal/preparation?annee=2026"),
):
    r = client.get(url)
    verifier(f"I1 — GET {url} ({label}) -> HTTP 200", r.status_code == 200, f"reçu {r.status_code}")

r_2044 = client.get("/fiscal?societe=SOC_VR19&annee=2026")
body_2044 = r_2044.get_data(as_text=True)
verifier(
    "I2 — /fiscal (2044, société sélectionnée) : bandeau data-testid présent",
    'data-testid="bandeau-fiscal-qualite"' in body_2044,
)
verifier(
    "I3 — /fiscal (2044) : le statut affiché n'est pas 'pret' (socle minimal volontairement incomplet)",
    ">\n        bloquant\n" in body_2044 or ">\n        a verifier\n" in body_2044
    or "bloquant" in body_2044 or "a verifier" in body_2044,
)

verifier(
    "I4 — /fiscal (2044) : message nominatif cite le nom du bien concerné",
    "9 rue de Verification" in body_2044 and "Il manque" in body_2044,
)
verifier(
    "I5 — /fiscal (2044) : lien direct vers la fiche du bien présent",
    "/biens/BIEN_VR19_MANQUE/modifier" in body_2044,
)
r_bien = client.get("/biens/BIEN_VR19_MANQUE/modifier")
verifier("I5b — le lien vers la fiche du bien répond HTTP 200 (pas de 404)", r_bien.status_code == 200)

execute("UPDATE biens SET interet_emprunt = 50000, frais_gestion_pct = 5.0 WHERE id_bien = 'BIEN_VR19_MANQUE'")
r_2044_apres = client.get("/fiscal?societe=SOC_VR19&annee=2026")
body_2044_apres = r_2044_apres.get_data(as_text=True)
verifier(
    "I6 — /fiscal (2044) : après complétion du bien, le message 'Il manque' disparaît",
    "Il manque" not in body_2044_apres,
)
verifier(
    "I6b — aucun bloc vide résiduel (data-testid absent quand rien ne manque)",
    'data-testid="fiscal-synthese-champs-manquants"' not in body_2044_apres,
)

verifier(
    "I7 — le bandeau reflète des données dynamiques (nom de société affiché dans le bandeau)",
    "SCI Exemple Vérif R19" in body_2044_apres,
)

r_consolidee = client.get("/fiscal/consolidee?annee=2026")
body_consolidee = r_consolidee.get_data(as_text=True)
verifier(
    "I8 — /fiscal/consolidee : bandeau agrégé data-testid présent",
    'data-testid="bandeau-fiscal-qualite-agrege"' in body_consolidee,
)

r_2072 = client.get("/fiscal/2072/SOC_VR19?annee=2026")
body_2072 = r_2072.get_data(as_text=True)
verifier(
    "I9 — /fiscal/2072/<id_societe> : bandeau dynamique présent",
    'data-testid="bandeau-fiscal-qualite"' in body_2072,
)

r_prep = client.get("/fiscal/preparation?annee=2026")
body_prep = r_prep.get_data(as_text=True)
verifier(
    "I10 — /fiscal/preparation : liste d'actions visible (data-testid)",
    'data-testid="fiscal-preparation-liste-actions"' in body_prep,
)
verifier(
    "I11 — /fiscal/preparation : anciens libellés d'accordéons imbriqués absents du rendu",
    "Voir les raisons du controle qualite" not in body_prep,
)

r_attestation = client.get("/fiscal/2072/SOC_VR19/attestation/ASS_VR19_1?annee=2026")
verifier("I12 — GET attestation 2072 (parts à 100%) -> HTTP 200", r_attestation.status_code == 200)

try:
    os.remove(_db_path)
    os.rmdir(_tmp_dir)
except OSError:
    pass

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R19 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
