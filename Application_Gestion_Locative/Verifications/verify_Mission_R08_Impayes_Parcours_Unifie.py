"""Documentation retirée de la version publique."""
import sys
import io
import sqlite3
import tempfile
from pathlib import Path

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

gestion_py = _lire('db/gestion.py')
verifier("db/gestion.py — fonction get_palier_impaye(id_locataire)",
         "def get_palier_impaye(id_locataire):" in gestion_py)
verifier("db/gestion.py — fonction get_montant_du_et_detail(id_locataire) (constat #9)",
         "def get_montant_du_et_detail(id_locataire):" in gestion_py)
verifier("db/gestion.py — constante PALIERS_IMPAYES à 4 paliers",
         "PALIERS_IMPAYES = {" in gestion_py
         and "'Relance amiable'" in gestion_py
         and "'Relance insistante'" in gestion_py
         and "'Mise en demeure'" in gestion_py
         and "'Contentieux (commandement / judiciaire)'" in gestion_py)
verifier("db/gestion.py — verrou D3 : paliers 3 et 4 à validation explicite obligatoire",
         "PALIERS_VALIDATION_EXPLICITE_OBLIGATOIRE = (3, 4)" in gestion_py)
verifier("db/gestion.py — clore_contentieux refuse une clôture sans motif (retour bool exploitable)",
         "if not (motif_cloture or '').strip():\n        return False" in gestion_py)
verifier("database.py — get_palier_impaye et get_montant_du_et_detail exportés",
         "get_palier_impaye" in _lire('database.py') and "get_montant_du_et_detail" in _lire('database.py'))

relances_py = _lire('routes/locatif/relances.py')
contentieux_py = _lire('routes/locatif/contentieux.py')
verifier("routes/locatif/relances.py — relances_liste utilise get_palier_impaye",
         "palier_info = get_palier_impaye(id_loc)" in relances_py)
verifier("routes/locatif/relances.py — relance_apercu utilise get_palier_impaye",
         relances_py.count("get_palier_impaye(id_locataire)") >= 3)
verifier("routes/locatif/relances.py — relance_email utilise get_palier_impaye (plus de calcul local seul)",
         "palier_info = get_palier_impaye(id_locataire)" in relances_py)
verifier("routes/locatif/relances.py — montant dû centralisé (get_montant_du_et_detail) dans les 3 canaux",
         relances_py.count("get_montant_du_et_detail(id_locataire)") == 3)
verifier("routes/locatif/contentieux.py — contentieux_liste injecte le palier unifié",
         "c['palier'] = get_palier_impaye(c['id_locataire'])" in contentieux_py)
verifier("routes/locatif/contentieux.py — contentieux_detail injecte le palier unifié",
         "palier = get_palier_impaye(id_locataire)" in contentieux_py)
verifier("routes/locatif/contentieux.py — score de risque réel toujours présent (héritage R00, non régressé)",
         "c['score_risque'] = get_score_risque_locataire(c['id_locataire'])" in contentieux_py)
verifier("routes/locatif/contentieux.py — ouvrir_contentieux_route journalise fidèlement (héritage R00, non régressé)",
         "'Ouverture du dossier'" in contentieux_py and "'Relance email envoyée',\n                               " not in contentieux_py)

apercu_tpl = _lire('templates/relance_apercu.html')
pdf_tpl = _lire('templates/relance_pdf.html')
verifier("relance_apercu.html — objet palier 1 : Rappel — loyer impayé",
         "Objet : Rappel — loyer impayé" in apercu_tpl)
verifier("relance_apercu.html — objet palier 2 : Relance — loyer impayé, sans relance invoquée",
         "Objet : Relance — loyer impayé<" in apercu_tpl)
verifier("relance_apercu.html — objet palier 3 : Mise en demeure de payer — loyers impayés (texte inchangé)",
         "Objet : Mise en demeure de payer — loyers impayés" in apercu_tpl)
verifier("relance_pdf.html — mêmes 3 objets gradués que l'aperçu écran",
         "Objet : Rappel — loyer impayé" in pdf_tpl
         and "Objet : Relance — loyer impayé<" in pdf_tpl
         and "Objet : Mise en demeure de payer — loyers impayés" in pdf_tpl)
verifier("relance_apercu.html — bandeau du palier retenu + forçage manuel explicite",
         "palier_force" in apercu_tpl)
verifier("routes/locatif/relances.py — palier 4 redirige vers le dossier contentieux (hors périmètre relance simple)",
         relances_py.count("palier_info['palier'] == 4 and not palier_force") == 2)

liste_tpl = _lire('templates/contentieux_liste.html')
detail_tpl = _lire('templates/contentieux_detail.html')
relances_liste_tpl = _lire('templates/relances_liste.html')
verifier("contentieux_liste.html — badge palier unifié affiché par ligne",
         "c['palier']" in liste_tpl and "p['label']" in liste_tpl)
verifier("contentieux_liste.html — seuils score de risque harmonisés avec contentieux_detail.html (30/60)",
         "< 30" in liste_tpl and "< 60" in liste_tpl
         and "< 30" in detail_tpl and "< 60" in detail_tpl)
verifier("contentieux_detail.html — frise du parcours gradué à 4 paliers (Bootstrap seul, pas de lib JS)",
         "Parcours gradué" in detail_tpl and "paliers_impayes[n]" in detail_tpl)
verifier("contentieux_detail.html — motif de clôture obligatoire (héritage R04, non régressé)",
         'name="motif_cloture"' in detail_tpl and 'required' in detail_tpl)
verifier("contentieux_detail.html — confirmation renforcée si solde dû > 0 (héritage R04, non régressé)",
         "confirmationAbandonCreance" in detail_tpl)
verifier("relances_liste.html — badge « Dossier contentieux ouvert » avec lien croisé",
         "Dossier contentieux ouvert" in relances_liste_tpl
         and "url_for('locatif.contentieux_detail'" in relances_liste_tpl)
verifier("relances_liste.html — garde-fou renforcé sur le bouton Contentieux si nb_relances == 0",
         "Aucune relance envoyée à ce locataire" in relances_liste_tpl)
verifier("relances_liste.html — url_for harmonisés vers locatif.xxx (constat #8)",
         "url_for('relance_apercu'" not in relances_liste_tpl
         and "url_for('relance_email'" not in relances_liste_tpl
         and "url_for('relances_liste'" not in relances_liste_tpl
         and "url_for('locatif.relance_apercu'" in relances_liste_tpl)
verifier("relance_apercu.html — url_for harmonisés vers locatif.xxx (constat #8)",
         "url_for('relance_pdf'" not in apercu_tpl and "url_for('relances_liste'" not in apercu_tpl)

auto_py = _lire('db/automatisation.py')
verifier("db/automatisation.py — acte 'preparation_relance' ajouté à ACTES_AUTOMATISABLES (registre R07 réutilisé)",
         "'preparation_relance': {" in auto_py)
verifier("db/automatisation.py — pas de second mécanisme de réglage (mode_automatisation seule source)",
         auto_py.count("def mode_automatisation(") == 1)

try:
    import database
    from db import core as db_core

    tmp_dir = tempfile.mkdtemp(prefix="verify_r08_")
    db_path = str(Path(tmp_dir) / "gestion_test.db")
    db_core.DB_PATH = db_path
    database.DB_PATH = db_path
    database.init_db()

    from db.gestion import (
        get_palier_impaye, get_montant_du_et_detail, clore_contentieux,
        ouvrir_contentieux, DELAIS_RELANCE,
    )

    def _creer_locataire(id_loc, id_bien, montant_du=50000):
        conn = sqlite3.connect(db_path)
        conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_v', 'SCI V', 0)")
        conn.execute("""INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, archive)
                         VALUES (?, 'soc_v', ?, 70000, 6000, 50.0, 0)""", (id_bien, id_bien))
        conn.execute("""INSERT OR IGNORE INTO locataires
                            (id_locataire, identite_complete, id_bien_affecte,
                             date_entree_bail, date_expiration_bail, statut_locataire,
                             loyer_hc_bail, charges_bail, depot_garantie,
                             loyer_hc_indexe, solde_report, charges_actuelles, email_contact)
                         VALUES (?, ?, ?, '2024-01-01', '2026-12-31', 'Actif',
                                 70000, 6000, 70000, 70000, 0, 6000, 'v@example.com')""",
                     (id_loc, id_loc, id_bien))
        conn.execute("""INSERT INTO flux_financiers
                            (id_transaction, mois_facturation, id_locataire,
                             loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel,
                             statut_paiement, archive)
                         VALUES (?, '2026-01', ?, ?, 0, ?, 0, 'Impayé', 0)""",
                     (f"flux_{id_loc}", id_loc, montant_du, montant_du))
        conn.commit()
        conn.close()

    def _relance(id_loc, jours_avant):
        from datetime import date, timedelta
        d = (date.today() - timedelta(days=jours_avant)).isoformat()
        conn = sqlite3.connect(db_path)
        conn.execute("""INSERT INTO communications (id_locataire, date_communication, type_communication, objet, statut)
                         VALUES (?, ?, 'Relance email', 'Relance test', 'Envoyé')""", (id_loc, d))
        conn.commit()
        conn.close()

    _creer_locataire('v_sans_relance', 'bien_v1')
    p = get_palier_impaye('v_sans_relance')
    verifier("get_palier_impaye — locataire sans relance = palier 1", p['palier'] == 1)

    _creer_locataire('v_palier3', 'bien_v2')
    _relance('v_palier3', 30)
    _relance('v_palier3', 20)
    p = get_palier_impaye('v_palier3')
    verifier("get_palier_impaye — 2 relances + délai écoulé = palier 3 (Mise en demeure)", p['palier'] == 3)

    for niveau, id_loc, palier_attendu in [(2, 'v_c2', 3), (3, 'v_c3', 4), (4, 'v_c4', 4)]:
        _creer_locataire(id_loc, f'bien_{id_loc}')
        id_c = ouvrir_contentieux(id_loc, 50000)
        conn = sqlite3.connect(db_path)
        conn.execute("UPDATE contentieux SET niveau_escalade=? WHERE id_contentieux=?", (niveau, id_c))
        conn.commit()
        conn.close()
        p = get_palier_impaye(id_loc)
        verifier(f"get_palier_impaye — contentieux niveau_escalade={niveau} = palier {palier_attendu}",
                 p['palier'] == palier_attendu)

    _creer_locataire('v_solde_zero', 'bien_v_zero', montant_du=0)
    id_c_zero = ouvrir_contentieux('v_solde_zero', 0)
    resultat_zero = clore_contentieux(id_c_zero, notes='', motif_cloture='Soldé')
    verifier("clore_contentieux — solde nul + motif = clôture acceptée", resultat_zero is not False)

    _creer_locataire('v_solde_positif', 'bien_v_positif', montant_du=80000)
    id_c_positif = ouvrir_contentieux('v_solde_positif', 80000)
    resultat_sans_motif = clore_contentieux(id_c_positif, notes='', motif_cloture='')
    verifier("clore_contentieux — refuse la clôture sans motif (retour False, pas de fail silencieux)",
             resultat_sans_motif is False)
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT statut FROM contentieux WHERE id_contentieux=?", (id_c_positif,)).fetchone()
    conn.close()
    verifier("clore_contentieux — dossier reste Ouvert en base après refus", row[0] == 'Ouvert')

    _creer_locataire('v_montant', 'bien_v_montant', montant_du=123456)
    d1 = get_montant_du_et_detail('v_montant')
    d2 = get_montant_du_et_detail('v_montant')
    verifier("get_montant_du_et_detail — montant strictement identique à deux appels successifs",
             d1['montant_total_centimes'] == d2['montant_total_centimes'] == 123456)

    verifier("DELAIS_RELANCE — valeurs inchangées (Lot 61, non régressé)",
             DELAIS_RELANCE == {0: 0, 1: 8, 2: 15})

    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True
    client = _app.app.test_client()

    resp1 = client.get('/relances/v_sans_relance')
    html1 = resp1.data.decode('utf-8')
    verifier("Comparaison avant/après — palier 1 : objet = 'Rappel — loyer impayé' (jamais Mise en demeure)",
             resp1.status_code == 200
             and 'Rappel' in html1
             and 'Objet : Mise en demeure de payer' not in html1)

    resp3 = client.get('/relances/v_palier3')
    html3 = resp3.data.decode('utf-8')
    verifier("Comparaison avant/après — palier 3 : objet = 'Mise en demeure de payer — loyers impayés' (texte juridique intact)",
             resp3.status_code == 200
             and 'Objet : Mise en demeure de payer — loyers impayés' in html3)

    resp4 = client.get('/relances/v_c3', follow_redirects=False)
    verifier("Comparaison avant/après — palier 4 : redirection vers le dossier contentieux (pas de relance simple)",
             resp4.status_code == 302 and '/contentieux/v_c3' in resp4.headers.get('Location', ''))

    resp_pdf = client.get('/relances/v_palier3/pdf')
    verifier("relance_pdf — génération PDF toujours fonctionnelle après modification du template (200 ou moteur absent)",
             resp_pdf.status_code in (200, 302))

except Exception as exc:  # pragma: no cover - diagnostic seulement
    import traceback
    verifier("Vérifications dynamiques — base SQLite jetable",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R08 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
