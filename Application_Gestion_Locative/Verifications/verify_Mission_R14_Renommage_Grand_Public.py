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

flux_liste = _lire('templates/flux_liste.html')
base_html = _lire('templates/base.html')
verifier("A1 — flux_liste.html : titre/page_title renommés",
         "Loyers & paiements" in flux_liste and "Flux financiers" not in flux_liste)
verifier("A2 — base.html : entrée de menu flux renommée",
         'data-navlabel="Loyers &amp; paiements"' in base_html
         and "Flux financiers" not in base_html)

flux_form = _lire('templates/flux_form.html')
flux_py = _lire('routes/flux.py')
verifier("A3 — flux_form.html : label 'Référence du paiement' (plus de 'ID Transaction')",
         "Référence du paiement" in flux_form and "ID Transaction" not in flux_form)
verifier("A4 — flux_form.html : titre '{{ action }} un paiement'",
         "un paiement{% endblock %}" in flux_form)
verifier("A5 — routes/flux.py : messages flash 'Paiement' (plus de 'Transaction' visible)",
         'flash(f"Paiement «' in flux_py and 'flash(\'Paiement mis à jour' in flux_py)
verifier("A6 — routes/flux.py : messages génériques reformulés sans 'administrateur'",
         "Contactez l'administrateur" not in flux_py
         and "journal (Paramètres > Traçabilité)" in flux_py)

rapprochement_html = _lire('templates/rapprochement.html')
verifier("A7 — rapprochement.html : 'Paiement lié' (plus de 'Transaction liée')",
         "Paiement lié" in rapprochement_html and "Transaction liée" not in rapprochement_html)

rapprochement_py = _lire('routes/rapprochement.py')
module_rapprochement_py = _lire('db/rapprochement_loyers.py')
verifier("A8 — routes/rapprochement.py et db/rapprochement_loyers.py : préfixes techniques 'a_verifier:'/'a_arbitrer:' absents",
         "a_verifier:" not in rapprochement_py and "a_arbitrer:" not in rapprochement_py
         and "a_verifier:" not in module_rapprochement_py and "a_arbitrer:" not in module_rapprochement_py)
verifier("A9 — db/rapprochement_loyers.py : 'Transaction cible introuvable' reformulé",
         "Transaction cible introuvable" not in rapprochement_py
         and "Transaction cible introuvable" not in module_rapprochement_py
         and '"Paiement cible introuvable."' in module_rapprochement_py)

depenses_py = _lire('routes/depenses.py')
verifier("A10 — routes/depenses.py : préfixe technique 'a_verifier:' retiré des flash()",
         "a_verifier:" not in depenses_py and "a_arbitrer:" not in depenses_py)

compta_dashboard = _lire('templates/_comptabilite_dashboard_contenu.html')
compta_cockpit = _lire('templates/comptabilite_cockpit.html')
verifier("B1 — _comptabilite_dashboard_contenu.html : lien 'Points à vérifier' (plus de 'Pré-compta contrôle')",
         "Points à vérifier" in compta_dashboard and "Pré-compta contrôle" not in compta_dashboard)
verifier("B2 — comptabilite_cockpit.html : titre 'Points à vérifier avant clôture'",
         "Points à vérifier avant clôture" in compta_cockpit
         and "Pré-compta contrôle" not in compta_cockpit
         and "Cockpit" not in compta_cockpit.split('{% block content %}')[0])

verifier("B3 — base.html : plus de 'Pré-compta contrôle' + hub comptable unique present",
         'Pré-compta contrôle' not in base_html
         and 'data-navid="compta_hub"' in base_html)

helpers_py = _lire('helpers.py')
app_py = _lire('app.py')
compta_rappr_liste = _lire('templates/comptabilite_rapprochements_liste.html')
verifier("B4 — helpers.py : dictionnaires de libellés statuts/types de rapprochement",
         "LIBELLES_STATUT_RAPPROCHEMENT" in helpers_py
         and "LIBELLES_TYPE_ORIGINE_RAPPROCHEMENT" in helpers_py)
verifier("B5 — app.py : filtres Jinja enregistrés",
         "libelle_statut_rapprochement" in app_py and "libelle_type_origine_rapprochement" in app_py)
verifier("B6 — comptabilite_rapprochements_liste.html : filtres appliqués sur statut/type_origine",
         "r.statut|libelle_statut_rapprochement" in compta_rappr_liste
         and "r.type_origine|libelle_type_origine_rapprochement" in compta_rappr_liste)

echeancier_html = _lire('templates/echeancier.html')
verifier("B7 — helpers.py : filtre libelle_type_document ajouté",
         "def libelle_type_document(type_document):" in helpers_py)
verifier("B8 — echeancier.html : filtre appliqué sur le menu déroulant de type de document",
         "t|libelle_type_document" in echeancier_html)

index_html = _lire('templates/index.html')
a_traiter_html = _lire('templates/a_traiter.html')
verifier("C1 — index.html : badge 'P0/P1' brut remplacé",
         "Urgent / À vérifier bientôt" in index_html)
verifier("C2 — a_traiter.html : badges P0/P1/P2 remplacés par Urgent/À vérifier bientôt/Pour information",
         "Urgent {{ regroupements.nb_p0 }}" in a_traiter_html
         and "À vérifier bientôt {{ regroupements.nb_p1 }}" in a_traiter_html
         and "Pour information {{ regroupements.nb_p2 }}" in a_traiter_html)
verifier("C3 — a_traiter.html : badge 'Direct a qualifier' reformulé",
         "Direct a qualifier" not in a_traiter_html and "A verifier manuellement" in a_traiter_html)
checklist_documents_py = _lire('services/checklist_documents.py')
verifier("C4 — services/checklist_documents.py : libellé 'Direct a qualifier' reformulé",
         "'Direct a qualifier'" not in checklist_documents_py)
a_traiter_py = _lire('services/a_traiter.py')
verifier("C5 — services/a_traiter.py : preset 'P0/P1' reformulé (identifiant technique conservé)",
         '"label": "P0/P1"' not in a_traiter_py
         and '"id": "p0p1"' in a_traiter_py)

saisie_guidee_html = _lire('templates/saisie_guidee.html')
verifier("C6 — saisie_guidee.html : titre reformulé sans 'Minimum avant bascule'",
         "informations essentielles à compléter" in saisie_guidee_html
         and "Minimum avant bascule" not in saisie_guidee_html)

controle_bascule_html = _lire('templates/controle_bascule.html')
verifier("C7 — controle_bascule.html : codes DEC-xxx du texte libre déplacés en <details>",
         "<details" in controle_bascule_html
         and "DEC-055 autorise une bascule partielle P1" not in controle_bascule_html)
verifier("C8 — controle_bascule.html : statuts 'hors scope'/'a arbitrer' reformulés en affichage",
         "'non suivi par le logiciel'" in controle_bascule_html
         and "'à décider'" in controle_bascule_html)

biens_form_html = _lire('templates/biens_form.html')
verifier("C9 — biens_form.html : champ 'Réserve de pilotage (DEC-055)' reformulé",
         "Ce bien est-il suivi pour ses loyers dans l'application ?" in biens_form_html
         and "Réserve de pilotage (DEC-055)" not in biens_form_html
         and "Cycle locatif non prouvé (DEC-055)" not in biens_form_html)
biens_liste_html = _lire('templates/biens_liste.html')
verifier("C10 — biens_liste.html : badge 'Cycle locatif non prouvé' reformulé",
         "Suivi des loyers non encore vérifié" in biens_liste_html
         and 'title="DEC-055' not in biens_liste_html)

verifier("C11 — base.html : macro nav_couverture_badge avec texte explicite (plus de mot brut seul)",
         ">Suivi partiel sur certains biens</span>" in base_html
         and ">Non suivi</span>" in base_html
         and '>partiel</span>' not in base_html)

couverture_reelle_html = _lire('templates/couverture_reelle.html')
verifier("C12 — base.html : menu 'Suivi & diagnostic' (plus de 'Couverture réelle - diagnostic')",
         'data-navlabel="Suivi &amp; diagnostic"' in base_html
         and "Couverture réelle - diagnostic" not in base_html)
verifier("C13 — couverture_reelle.html : titre de page déjà 'Suivi & diagnostic' (cohérent)",
         "Suivi & diagnostic{% endblock %}" in couverture_reelle_html)

compta_alertes_html = _lire('templates/_comptabilite_a_verifier_contenu.html')
verifier("C14 — comptabilite_dashboard.html : libellé unifié 'Paiements à vérifier'",
         "Paiements à vérifier" in compta_dashboard)
verifier("C15 — comptabilite_cockpit.html : carte 'Paiements a verifier' (fusion Encaissements/Mouvements)",
         "<strong>Paiements a verifier</strong>" in compta_cockpit
         and "Encaissements a rapprocher" not in compta_cockpit
         and "Mouvements a traiter" not in compta_cockpit)
verifier("C16 — comptabilite_alertes.html : section 2 renommée 'Paiements à vérifier'",
         "2. Paiements à vérifier" in compta_alertes_html)

depenses_liste_html = _lire('templates/depenses_liste.html')
communications_liste_html = _lire('templates/communications_liste.html')
edl_liste_html = _lire('templates/edl_liste.html')
sinistres_liste_html = _lire('templates/sinistres_liste.html')
verifier("C17 — Boutons de création alignés sur le verbe 'Ajouter'",
         "Ajouter une dépense" in depenses_liste_html
         and "Ajouter une communication" in communications_liste_html
         and "Ajouter un état des lieux" in edl_liste_html
         and "Ajouter un sinistre" in sinistres_liste_html)

verifier("D1 — flux_liste.html : endpoint technique flux_liste toujours présent",
         "url_for('flux_liste')" in base_html)
verifier("D2 — comptabilite_cockpit.html : endpoint technique cockpit_pre_comptabilite_hub conservé",
         "cockpit_pre_comptabilite_hub" in compta_cockpit)
verifier("D3 — flux_form.html : name='id_transaction' technique conservé (colonne SQL)",
         'name="id_transaction"' in flux_form)

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R14 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       → {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
