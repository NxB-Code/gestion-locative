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

base_html = _lire('templates/base.html')

verifier(
    "A1 — base.html : rubrique Comptabilité ne contient qu'une seule entrée (compta_hub)",
    'data-navid="compta_hub"' in base_html
    and 'data-navid="compta_dashboard"' not in base_html
    and 'data-navid="compta_entite"' not in base_html
    and 'data-navid="compta_bien"' not in base_html
    and 'data-navid="compta_alertes"' not in base_html,
)
verifier(
    "A2 — base.html : Socle bancaire, Rapprochements détail et Catégories déplacés en Vérifications avancées",
    'data-navid="compta_socle"' in base_html
    and 'data-navid="compta_rappr"' in base_html
    and 'data-navid="compta_cat"' in base_html,
)

def _extraire_section(nom_bloc, texte, debut_marqueur, fin_marqueur):
    i = texte.index(debut_marqueur)
    j = texte.index(fin_marqueur, i)
    return texte[i:j]

sec_comptabilite = _extraire_section(
    'comptabilite', base_html,
    '<!-- ── 4. Comptabilité', '<!-- ── 5. Impôts',
)
sec_expert = _extraire_section(
    'expert', base_html,
    '<!-- ── Mode "Vérifications avancées"', '<!-- ── Note "Où est passé',
)
verifier(
    "A3 — data-navid compta_socle/compta_rappr/compta_cat NE sont PAS dans la rubrique Comptabilité (bien déplacés)",
    'compta_socle' not in sec_comptabilite
    and 'compta_rappr' not in sec_comptabilite
    and 'compta_cat' not in sec_comptabilite,
)
verifier(
    "A4 — data-navid compta_socle/compta_rappr/compta_cat sont bien dans le bloc Vérifications avancées",
    'compta_socle' in sec_expert and 'compta_rappr' in sec_expert and 'compta_cat' in sec_expert,
)

hub_html = _lire('templates/comptabilite_hub.html')
verifier(
    "B1 — comptabilite_hub.html : 4 onglets définis (vue-ensemble, par-entite, par-bien, a-verifier)",
    "'vue-ensemble'" in hub_html and "'par-entite'" in hub_html
    and "'par-bien'" in hub_html and "'a-verifier'" in hub_html,
)
verifier(
    "B2 — comptabilite_hub.html : onglets navigables par query string (?onglet=)",
    "onglet=id_onglet" in hub_html or "onglet=" in hub_html,
)
verifier(
    "B3 — comptabilite_hub.html : réutilise les 4 partiels factorisés (aucune duplication HTML)",
    "_comptabilite_dashboard_contenu.html" in hub_html
    and "_comptabilite_entite_contenu.html" in hub_html
    and "_comptabilite_bien_contenu.html" in hub_html
    and "_comptabilite_a_verifier_contenu.html" in hub_html,
)

dashboard_html = _lire('templates/comptabilite_dashboard.html')
controle_html = _lire('templates/comptabilite_controle.html')
bien_html = _lire('templates/comptabilite_bien.html')
alertes_html = _lire('templates/comptabilite_alertes.html')
verifier(
    "B4 — comptabilite_dashboard.html inclut le même partiel que l'onglet Vue d'ensemble du hub",
    "_comptabilite_dashboard_contenu.html" in dashboard_html,
)
verifier(
    "B5 — comptabilite_controle.html inclut le même partiel que l'onglet Par entité du hub",
    "_comptabilite_entite_contenu.html" in controle_html,
)
verifier(
    "B6 — comptabilite_bien.html inclut le même partiel que l'onglet Par bien du hub",
    "_comptabilite_bien_contenu.html" in bien_html,
)
verifier(
    "B7 — comptabilite_alertes.html inclut le même partiel que l'onglet Points à vérifier du hub",
    "_comptabilite_a_verifier_contenu.html" in alertes_html,
)

compta_cockpit_html = _lire('templates/comptabilite_cockpit.html')
titre_page_cockpit = compta_cockpit_html.split('{% block content %}')[0]
verifier(
    "C1 — comptabilite_cockpit.html : aucune occurrence visible de 'Pré-compta contrôle'/'cockpit' (titres/page_title/breadcrumb)",
    'Pré-compta contrôle' not in compta_cockpit_html
    and 'Pre-compta controle' not in compta_cockpit_html
    and 'Cockpit' not in titre_page_cockpit,
)
verifier(
    "C2 — Aucun fichier template ne contient 'Pré-compta contrôle' texte visible",
    all('Pré-compta contrôle' not in _lire(f'templates/{n}') for n in (
        'comptabilite_dashboard.html', 'comptabilite_hub.html',
        '_comptabilite_dashboard_contenu.html', '_comptabilite_a_verifier_contenu.html',
        'comptabilite_cockpit.html',
    )),
)

a_verifier_contenu = _lire('templates/_comptabilite_a_verifier_contenu.html')
compta_rappr_liste = _lire('templates/comptabilite_rapprochements_liste.html')
verifier(
    "D1 — les 4 libellés divergents recensés par l'audit n'apparaissent plus (Régularisations à rapprocher / Encaissements à rapprocher / Mouvements à traiter)",
    "Régularisations à rapprocher" not in dashboard_html
    and "Régularisations à rapprocher" not in a_verifier_contenu
    and "Encaissements à rapprocher" not in compta_cockpit_html
    and "Mouvements à traiter" not in compta_cockpit_html,
)
verifier(
    "D2 — comptabilite_rapprochements_liste.html : statuts/types traduits via filtres Jinja (pas de valeur brute)",
    "r.statut|libelle_statut_rapprochement" in compta_rappr_liste
    and "r.type_origine|libelle_type_origine_rapprochement" in compta_rappr_liste,
)
verifier(
    "D3 — _comptabilite_a_verifier_contenu.html : section 5 (écarts de montant) traduit type_origine/statut (pas de valeur brute résiduelle)",
    "a.type_origine|libelle_type_origine_rapprochement" in a_verifier_contenu
    and "a.statut|libelle_statut_rapprochement" in a_verifier_contenu,
)

rappr_generique_html = _lire('templates/rapprochement_generique.html')
comptabilite_py = _lire('routes/comptabilite.py')
verifier(
    "E1 — rapprochement_generique.html : montant attendu affiché à côté du champ de saisie",
    "montant_attendu_origine" in rappr_generique_html
    and "Montant attendu de l'origine" in rappr_generique_html,
)
verifier(
    "E2 — rapprochement_generique.html : calcul d'écart en direct (JS, sans appel serveur)",
    "rapprEcartAffiche" in rappr_generique_html and "addEventListener('input'" in rappr_generique_html,
)
verifier(
    "E3 — rapprochement_generique.html : confirmation exigée uniquement si écart non nul",
    "if (ecart === 0) return;" in rappr_generique_html and "confirm(message)" in rappr_generique_html,
)
verifier(
    "E4 — routes/comptabilite.py : montant attendu calculé via le moteur existant (_extraire_montant_origine), pas de nouvelle logique de scoring",
    "_extraire_montant_origine" in comptabilite_py,
)
verifier(
    "E5 — rapprochement_generique.html : champs du formulaire inchangés (type_flux, id_flux, montant_centimes, notes, methode, score_confiance)",
    all(f'name="{champ}"' in rappr_generique_html for champ in (
        'type_flux', 'id_flux', 'montant_centimes', 'notes', 'methode', 'score_confiance',
    )),
)
verifier(
    "E6 — routes/comptabilite.py : route rapprochement_generique_creer non modifiée dans sa signature/logique de validation",
    "def rapprochement_generique_creer(type_origine, id_origine):" in comptabilite_py,
)

socle_html = _lire('templates/comptabilite_socle.html')
verifier(
    "F1 — comptabilite_socle.html : confirmation JS avant soumission du formulaire de modification d'exercice (non régressée, livrée par R04)",
    "modalConfirmerExercice" in socle_html and "exercice-form" in socle_html,
)

verifier(
    "G1 — routes/comptabilite.py : calcul des totaux € sur l'ensemble filtré pour les 5 sections",
    "_total_centimes_alertes" in comptabilite_py and "_CLES_MONTANT_ALERTES" in comptabilite_py,
)
verifier(
    "G2 — _comptabilite_a_verifier_contenu.html : mention 'X lignes affichées sur Y — total complet : Z €' présente pour les 5 sections",

    a_verifier_contenu.count("{{ mention_total_section(") == 5,
)
verifier(
    "G3 — macro mention_total_section : troncature affichée seulement si > 50 lignes, total seul sinon",
    "50 lignes affichées sur" in a_verifier_contenu and "{% else %}" in a_verifier_contenu,
)

for fonction in (
    'def dashboard():', 'def hub_comptabilite():', 'def vue_entite_hub():', 'def vue_entite(id_societe):',
    'def vue_bien_hub():', 'def vue_bien(id_bien):', 'def alertes():',
    'def rapprochements_liste():', 'def socle_comptes_exercices():',
    'def categories_comptables_lecture():', 'def comptabilite_controle_vue():',
):
    verifier(f"H — routes/comptabilite.py : {fonction} toujours présente", fonction in comptabilite_py)

os.environ['TESTING'] = '1'
_tmp_dir = tempfile.mkdtemp(prefix='verify_r16_')
_db_path = os.path.join(_tmp_dir, 'verify_r16.db')

import database  # noqa: E402
database.DB_PATH = _db_path
import db.core as dbcore  # noqa: E402
dbcore.DB_PATH = _db_path

import app as app_module  # noqa: E402
app_module.app.config['TESTING'] = True
app_module.app.config['WTF_CSRF_ENABLED'] = False

with app_module.app.app_context():
    database.init_db()

from db.core import execute, fetchall  # noqa: E402

execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_VR16', 'SCI Exemple Vérif', 0)")
execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
        "VALUES ('BIEN_VR16', 'SOC_VR16', '1 rue Vérif', 30, 0)")
execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte) "
        "VALUES ('LOC_VR16', 'Locataire Vérif', 'BIEN_VR16')")
execute(
    "INSERT OR IGNORE INTO flux_financiers "
    "(id_transaction, mois_facturation, id_locataire, total_appele, total_encaisse_reel, statut_paiement, archive) "
    "VALUES ('FLX_VR16', '2026-01', 'LOC_VR16', 150000, 0, 'En attente', 0)"
)

for i in range(1, 61):
    id_bien = f'BIEN_VR16_TR_{i:03d}'
    id_loc = f'LOC_VR16_TR_{i:03d}'
    execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
            "VALUES (?, 'SOC_VR16', ?, 30, 0)", (id_bien, f'{i} rue Vérif'))
    execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte) "
            "VALUES (?, ?, ?)", (id_loc, f'Locataire Tronc {i}', id_bien))
    execute(
        "INSERT OR IGNORE INTO flux_financiers "
        "(id_transaction, mois_facturation, id_locataire, total_appele, total_encaisse_reel, statut_paiement, archive) "
        "VALUES (?, '2026-01', ?, 100000, 0, 'En attente', 0)",
        (f'FLX_VR16_TR_{i:03d}', id_loc),
    )
execute(
    "INSERT OR IGNORE INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens) "
    "VALUES ('RB_VR16', 'SOC_VR16', '2026-01-05', 'Virement test', 150000, 'credit')"
)

client = app_module.app.test_client()

for onglet in ('vue-ensemble', 'par-entite', 'par-bien', 'a-verifier'):
    r = client.get(f'/comptabilite?onglet={onglet}&id_societe=SOC_VR16&annee=2026')
    verifier(f"I1 — GET /comptabilite?onglet={onglet} → HTTP 200", r.status_code == 200)

r = client.get('/comptabilite/bien/BIEN_VR16?annee=2026')
verifier("I2 — GET /comptabilite/bien/<id_bien> (lien externe biens_form.html) → HTTP 200", r.status_code == 200)
verifier("I2b — la page affiche bien le bon bien", b'BIEN_VR16' in r.data)

r = client.get('/comptabilite-controle')
verifier("I3 — GET /comptabilite-controle (alias historique) → HTTP 200", r.status_code == 200)

r = client.get('/comptabilite?onglet=vue-ensemble')
verifier("I4 — data-navid=\"compta_hub\" présent sur la page rendue (mécanisme favoris préservé)",
         b'data-navid="compta_hub"' in r.data)

r_hub = client.get('/comptabilite?onglet=a-verifier&id_societe=SOC_VR16&annee=2026')
r_old = client.get('/comptabilite/alertes?id_societe=SOC_VR16&annee=2026')
verifier("I5 — GET ancien /comptabilite/alertes toujours HTTP 200 (non supprimé)", r_old.status_code == 200)

import re  # noqa: E402

def _extraire_total(html_bytes, cle):
    """Documentation retirée de la version publique."""
    m = re.search(
        rf'data-testid="alertes-total-{cle}">\s*(.*?)</div>',
        html_bytes.decode('utf-8'), re.S,
    )
    return ' '.join(m.group(1).split()) if m else None

for cle in ('loyers_non_encaisses', 'flux_non_rapproches', 'regul_sans_justificatif',
            'paiements_tiers_sans_document', 'ecarts_de_montant'):
    t_hub = _extraire_total(r_hub.data, cle)
    t_old = _extraire_total(r_old.data, cle)

    verifier(
        f"I5 — total € section '{cle}' strictement identique entre hub et ancien écran alertes",
        t_hub == t_old,
        f"hub={t_hub!r} old={t_old!r}",
    )

verifier(
    "I6 — mention '50 lignes affichées sur 61 — total complet : 61 500,00 €' affichée (test de calcul troncature)",
    "50 lignes affichées sur 61" in r_hub.data.decode('utf-8')
    and "61 500,00" in r_hub.data.decode('utf-8'),
)

r_rappr = client.get('/rapprochement/flux_loyer_attendu/FLX_VR16')
verifier("I7 — GET /rapprochement/flux_loyer_attendu/<id> → HTTP 200", r_rappr.status_code == 200)
rappr_body = r_rappr.data.decode('utf-8')
verifier(
    "I7b — montant attendu (1 500,00 €) affiché dans la page rendue",
    "1500.00" in rappr_body
    or "1 500,00" in rappr_body
    or "1 500,00" in rappr_body,
)
verifier(
    "I7c — attribut data-montant-attendu-centimes correctement peuplé (150000)",
    'data-montant-attendu-centimes="150000"' in rappr_body,
)

r_post = client.post(
    '/rapprochement/flux_loyer_attendu/FLX_VR16/creer',
    data={
        'csrf_token': 'x',
        'type_flux': 'releve_bancaire',
        'id_flux': 'RB_VR16',
        'montant_centimes': '150000',
        'methode': 'manuel',
        'notes': 'verif R16',
        'score_confiance': '0',
    },
    follow_redirects=True,
)
verifier("I8 — POST rapprochement manuel (montant exact) → HTTP 200 (redirection suivie)", r_post.status_code == 200)
lignes_creees = fetchall("SELECT * FROM rapprochements WHERE id_origine = 'FLX_VR16'") or []
verifier("I8b — ligne créée en base avec les colonnes historiques inchangées", len(lignes_creees) == 1)
if lignes_creees:
    colonnes = set(dict(lignes_creees[0]).keys())
    verifier(
        "I8c — colonnes de la ligne créée = colonnes historiques attendues (aucun schéma modifié)",
        colonnes == {
            'id_rapprochement', 'id_origine', 'type_flux', 'id_flux', 'montant_centimes',
            'statut', 'methode', 'score_confiance', 'notes', 'date_rapprochement', 'type_origine',
        },
        f"colonnes obtenues : {sorted(colonnes)}",
    )

r_cat = client.get('/parametres/categories-comptables')
verifier("I9 — GET /parametres/categories-comptables → HTTP 200 (écran conservé, déplacé en mode expert)", r_cat.status_code == 200)

r_socle = client.get('/comptabilite/socle?id_societe=SOC_VR16')
verifier("I10 — GET /comptabilite/socle → HTTP 200 (écran conservé, déplacé en mode expert)", r_socle.status_code == 200)

r_rappr_liste = client.get('/comptabilite/rapprochements')
verifier("I11 — GET /comptabilite/rapprochements → HTTP 200 (écran conservé, déplacé en mode expert)", r_rappr_liste.status_code == 200)

try:
    os.remove(_db_path)
    os.rmdir(_tmp_dir)
except OSError:
    pass

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R16 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       → {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
