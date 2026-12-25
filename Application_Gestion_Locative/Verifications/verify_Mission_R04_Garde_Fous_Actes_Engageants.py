"""Documentation retirée de la version publique."""
import sys
import io
import os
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

fiscal_tpl = _lire('templates/fiscal_2072.html')
verifier("fiscal_2072.html — bouton attestation conditionné à parts_a_corriger",
         "{% if synthese.repartition and not parts_a_corriger %}" in fiscal_tpl)
verifier("fiscal_2072.html — lien 'Corriger la répartition' si incohérent",
         "Corriger la répartition" in fiscal_tpl
         and "societes.societes_modifier" in fiscal_tpl)
fiscal_att_tpl = _lire('templates/fiscal_2072_attestation.html')
verifier("fiscal_2072_attestation.html — bandeau non-imprimable si incohérence",
         "no-print" in fiscal_att_tpl and "ne doit pas être transmise en l'état" in fiscal_att_tpl)
fiscal_py = _lire('routes/fiscal.py')
verifier("routes/fiscal.py — contrôle serveur bloquant sur fiscal_2072_attestation",
         "parts_coherentes" in fiscal_py and "Attestation non générée" in fiscal_py)
fiscal_db = _lire('db/fiscal/associes.py')
verifier("db/fiscal/associes.py — calculer_repartition_resultat expose total_pct et parts_coherentes",
         "'total_pct':" in fiscal_db and "'parts_coherentes':" in fiscal_db)
verifier("db/fiscal.py — seuil de cohérence inchangé (0.5)",
         fiscal_db.count("abs(total_pct - 100) > 0.5") >= 1
         or fiscal_db.count("abs(total_pct - 100) <= 0.5") >= 1)

dg_tpl = _lire('templates/dg_restitution_form.html')
verifier("dg_restitution_form.html — modal de confirmation récapitulative",
         "modalConfirmerRestitutionDG" in dg_tpl)
verifier("dg_restitution_form.html — modal déclenché uniquement si statut Restitué",
         "statutSelect.value !== 'Restitué'" in dg_tpl)
verifier("dg_restitution_form.html — contrôles serveur existants non touchés (montant_restitue > montant_dg, date_remise_cles)",
         "date de remise des clés est obligatoire" in _lire('routes/locatif/dg.py')
         and "ne peut pas" in _lire('routes/locatif/dg.py'))

loc_tpl = _lire('templates/locataires_form.html')
verifier("locataires_form.html — modal de confirmation avec diff, actif seulement si bail_signe_ou_importe",
         "modalConfirmerBailSigne" in loc_tpl
         and "{% if action == 'Modifier' and bail_signe_ou_importe %}" in loc_tpl)
verifier("locataires_form.html — champ caché confirmation_bail_signe",
         'name="confirmation_bail_signe"' in loc_tpl)
loc_py = _lire('routes/locataires.py')
verifier("routes/locataires.py — UPDATE baux inchangé (aucun blocage serveur ajouté)",
         "WHERE id_locataire=? AND statut IN ('Signé','Importé')" in loc_py)
verifier("routes/locataires.py — journalisation distincte si confirmation_bail_signe='1'",
         "confirmation_bail_signe') == '1'" in loc_py
         and "'modification', 'bail', id_locataire" in loc_py)
verifier("routes/locataires.py — variable bail_signe_ou_importe calculée et transmise au template",
         "bail_signe_ou_importe = any(" in loc_py
         and "bail_signe_ou_importe=bail_signe_ou_importe" in loc_py)

edl_py = _lire('routes/edl.py')
verifier("routes/edl.py — edl_valider vérifie les éléments non renseignés avant écriture",
         "get_elements_edl_non_renseignes(id_edl)" in edl_py
         and "force = request.form.get('force') == '1'" in edl_py)
verifier("Verifications — page intermédiaire edl_valider_confirmation.html existe",
         (RACINE / 'templates' / 'edl_valider_confirmation.html').exists())
edl_confirm_tpl = _lire('templates/edl_valider_confirmation.html')
verifier("edl_valider_confirmation.html — bouton distinct 'Valider quand même'",
         "Valider quand même" in edl_confirm_tpl)
gestion_py = _lire('db/gestion.py')
verifier("db/gestion.py — sauvegarder_edl_elements marque renseigne=1 (seul point d'écriture)",
         "SET etat=?, commentaire=?, renseigne=1" in gestion_py)
verifier("db/gestion.py — get_elements_edl_non_renseignes existe",
         "def get_elements_edl_non_renseignes(id_edl):" in gestion_py)

travaux_tpl = _lire('templates/travaux_form.html')
verifier("travaux_form.html — sélecteur de taux TVA (20/10/5,5)",
         'name="taux_tva"' in travaux_tpl
         and 'value="200"' in travaux_tpl and 'value="100"' in travaux_tpl and 'value="55"' in travaux_tpl)
verifier("travaux_form.html — calcTTC/calcHT utilisent le taux sélectionné (plus de *1.2 en dur)",
         "ht * 1.2" not in travaux_tpl and "ttc / 1.2" not in travaux_tpl
         and "tauxTvaCourant()" in travaux_tpl)
travaux_py = _lire('routes/travaux.py')
verifier("routes/travaux.py — taux_tva lu/écrit sur ajout et modification, repli 200 si invalide",
         travaux_py.count("taux_tva not in (200, 100, 55)") == 2)
schema_py = _lire('db/schema.py')
verifier("db/schema.py — migration travaux.taux_tva INTEGER DEFAULT 200",
         '("travaux", "taux_tva", "INTEGER DEFAULT 200")' in schema_py)

contentieux_py = _lire('routes/locatif/contentieux.py')
verifier("routes/locatif/contentieux.py — motif obligatoire",
         "if not motif or motif not in MOTIFS_CLOTURE_CONTENTIEUX:" in contentieux_py)
verifier("routes/locatif/contentieux.py — blocage si solde dû > 0 et motif non autorisé",
         "if solde_du > 0:" in contentieux_py
         and "_MOTIFS_CLOTURE_AVEC_SOLDE_DU" in contentieux_py)
verifier("routes/locatif/contentieux.py — confirmation supplémentaire pour Abandon de créance avec solde",
         "confirmation_abandon_creance" in contentieux_py)
contentieux_tpl = _lire('templates/contentieux_detail.html')
verifier("contentieux_detail.html — select motif_cloture obligatoire (remplace textarea facultatif)",
         'name="motif_cloture"' in contentieux_tpl and 'required' in contentieux_tpl.split('name="motif_cloture"')[1][:400])
verifier("db/schema.py — migration contentieux.motif_cloture",
         '("contentieux", "motif_cloture", "TEXT DEFAULT \'\'")' in schema_py)
verifier("db/gestion.py — clore_contentieux persiste motif_cloture",
         "def clore_contentieux(id_contentieux, notes='', motif_cloture=''):" in gestion_py)

socle_tpl = _lire('templates/comptabilite_socle.html')
verifier("comptabilite_socle.html — modal de confirmation sur gabarit #modalInitialiserSocle2026",
         "modalConfirmerExercice" in socle_tpl and "modalInitialiserSocle2026" in socle_tpl)
verifier("comptabilite_socle.html — data-attributes avant/après pour le diff",
         "data-statut-avant" in socle_tpl and "data-debut-avant" in socle_tpl)
comptabilite_py = _lire('routes/comptabilite.py')
verifier("routes/comptabilite.py — socle_modifier_exercice non modifié (confirmation 100% client)",
         "def socle_modifier_exercice(id_societe, id_exercice):" in comptabilite_py)

journal_tpl = _lire('templates/journal_audit.html')
verifier("journal_audit.html — case à cocher obligatoire + bouton désactivé par défaut",
         'id="confirmationPurgeJournal"' in journal_tpl
         and 'id="btnPurgerJournal" class="btn btn-sm btn-outline-danger" disabled' in journal_tpl)
verifier("journal_audit.html — plus de confirm() JS générique sur le bouton Purger",
         "onclick=\"return confirm('Supprimer les entrées anciennes ?')\"" not in journal_tpl)
parametres_py = _lire('routes/parametres.py')
verifier("routes/parametres.py — route GET d'aperçu /journal/purger/apercu",
         "/journal/purger/apercu" in parametres_py and "def journal_purger_apercu():" in parametres_py)
verifier("routes/parametres.py — POST purge exige confirmation_purge_journal='1'",
         "confirmation_purge_journal') != '1':" in parametres_py)
operations_py = _lire('db/operations.py')
verifier("db/operations.py — compter_journal_audit_a_purger (comptage sans suppression)",
         "def compter_journal_audit_a_purger(nb_jours=365):" in operations_py)
verifier("db/operations.py — purger_journal_audit logique inchangée (DELETE identique)",
         "DELETE FROM journal_audit WHERE date_action < date('now', ? || ' days', 'localtime')" in operations_py)

verifier("Aucune fonction de calcul métier modifiée (calculer_penalite_dg absente des fichiers touchés par R04)",
         "def calculer_penalite_dg(" not in _lire('routes/locatif/dg.py'))
verifier("Migration documentaire migrations/R04_garde_fous_actes_engageants.sql présente",
         (RACINE / 'migrations' / 'R04_garde_fous_actes_engageants.sql').exists())

try:
    tmpdir = tempfile.mkdtemp(prefix="verify_r04_")
    donnees_dir = Path(tmpdir) / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")

    from db import core as db_core
    import database

    db_core.DB_PATH = db_path
    database.DB_PATH = db_path
    database.init_db()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    cols_travaux = [r[1] for r in conn.execute("PRAGMA table_info(travaux)").fetchall()]
    cols_contentieux = [r[1] for r in conn.execute("PRAGMA table_info(contentieux)").fetchall()]
    cols_edl = [r[1] for r in conn.execute("PRAGMA table_info(edl_elements)").fetchall()]
    verifier("Vérification dynamique — migration : travaux.taux_tva ajoutée", 'taux_tva' in cols_travaux)
    verifier("Vérification dynamique — migration : contentieux.motif_cloture ajoutée", 'motif_cloture' in cols_contentieux)
    verifier("Vérification dynamique — migration : edl_elements.renseigne ajoutée", 'renseigne' in cols_edl)

    conn.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) VALUES ('soc_v', 'SCI Verif', 'IR', 0)")
    conn.execute("""INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, archive)
                     VALUES ('bien_v', 'soc_v', '1 rue Verif', 70000, 6000, 40.0, 0)""")
    conn.execute("""INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte,
                        date_entree_bail, date_expiration_bail, statut_locataire,
                        loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, solde_report, charges_actuelles)
                     VALUES ('loc_v', 'Verif Test', 'bien_v', '2025-01-01', '2028-12-31', 'Actif',
                        70000, 6000, 70000, 70000, 0, 6000)""")
    conn.commit()
    conn.close()

    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True
    client = _app.app.test_client()

    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut) VALUES ('a1', 'soc_v', 'Assoc Un', 60, 'Actif')")
    conn.commit()
    conn.close()
    resp = client.get('/fiscal/2072/soc_v?annee=2025')
    verifier("Vérification dynamique — acte 1 (invalide) : bouton attestation absent si parts=60%",
             'Corriger la répartition' in resp.get_data(as_text=True))
    resp2 = client.get('/fiscal/2072/soc_v/attestation/a1?annee=2025', follow_redirects=True)
    verifier("Vérification dynamique — acte 1 (invalide) : accès direct URL attestation refusé",
             'ATTESTATION DE QUOTE-PART' not in resp2.get_data(as_text=True))
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut) VALUES ('a2', 'soc_v', 'Assoc Deux', 40, 'Actif')")
    conn.commit()
    conn.close()
    resp3 = client.get('/fiscal/2072/soc_v?annee=2025')
    verifier("Vérification dynamique — acte 1 (valide) : bouton attestation actif si parts=100%",
             'fiscal/2072/soc_v/attestation/a1' in resp3.get_data(as_text=True))

    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO contentieux (id_locataire, statut, montant_initial, montant_actuel) VALUES ('loc_v', 'Ouvert', 85000, 85000)")
    conn.commit()
    conn.close()
    resp4 = client.post('/contentieux/loc_v/clore', data={'motif_cloture': 'Soldé'}, follow_redirects=True)
    verifier("Vérification dynamique — acte 6 (invalide) : clôture bloquée si solde > 0 et motif incohérent",
             'Solde restant dû' in resp4.get_data(as_text=True))
    resp5 = client.post('/contentieux/loc_v/clore', data={
        'motif_cloture': 'Abandon de créance', 'confirmation_abandon_creance': '1',
    }, follow_redirects=True)
    conn = sqlite3.connect(db_path)
    statut_final = conn.execute("SELECT statut FROM contentieux WHERE id_locataire='loc_v'").fetchone()[0]
    conn.close()
    verifier("Vérification dynamique — acte 6 (valide) : clôture effective avec Abandon de créance confirmé",
             statut_final == 'Clos')

    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, date_action) VALUES ('creation','locataire','loc_v','Test', datetime('now','-400 days','localtime'))")
    conn.commit()
    conn.close()
    resp6 = client.get('/journal/purger/apercu?nb_jours=365')
    verifier("Vérification dynamique — acte 8 : aperçu JSON renvoie le nombre exact avant purge",
             resp6.get_json().get('nb_entrees') == 1)
    resp7 = client.post('/journal/purger', data={'nb_jours': '365'}, follow_redirects=True)
    verifier("Vérification dynamique — acte 8 (invalide) : purge bloquée sans case de confirmation",
             'case de confirmation' in resp7.get_data(as_text=True))

except Exception as exc:  # pragma: no cover - diagnostic seulement
    import traceback
    verifier("Vérification dynamique — scénarios base SQLite jetable",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R04 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
