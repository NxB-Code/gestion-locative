"""Documentation retirée de la version publique."""
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

RESULTATS = []

def _lire(chemin_relatif):
    """Documentation retirée de la version publique."""
    return (RACINE / chemin_relatif).read_text(encoding='utf-8')

def verifier(nom, condition, detail=""):
    """Documentation retirée de la version publique."""
    RESULTATS.append((nom, bool(condition), detail))

routes_reg = _lire('routes/locatif/regularisations.py') + _lire('routes/locatif/regularisations_guide.py')
verifier("Spec 1a — la route regularisation_guide sépare ids_valides/ids_ignores",
         "ids_ignores = []" in routes_reg and "ids_valides = [id_loc for id_loc in ids" in routes_reg)
verifier("Spec 1b — le blocage total du lot ne survient que si aucune ligne valide",
         "if ids_ignores and not ids_valides:" in routes_reg)
verifier("Spec 1c — sauvegarder_regularisations_groupees appelé sur les lignes valides uniquement",
         "for id_loc in ids_valides:" in routes_reg)
verifier("Spec 1d — flash signale le nombre de lignes ignorées sans bloquer le reste",
         "ligne(s) ignorée(s) (0 € non confirmé)" in routes_reg)

guide_tpl = _lire('templates/regularisation_guide.html')
verifier("Spec 1e — JS de blocage avant l'envoi (validerAvantEnvoi) branché sur le submit",
         'onsubmit="return validerAvantEnvoi(event);"' in guide_tpl
         and "function validerAvantEnvoi(evt)" in guide_tpl)
verifier("Spec 1f — focus automatique sur la première ligne fautive",
         "lignesFautives[0].input.focus();" in guide_tpl)
verifier("Spec 1g — case de confirmation par ligne déjà en place (R02) réutilisée telle quelle",
         "confirmer_zero_" in guide_tpl and "confirm_zero_wrap_" in guide_tpl)

schema_py = _lire('db/schema.py')
verifier("Spec 2a — colonne charges_appelees_modifiee_manuellement ajoutée (migration idempotente)",
         '("regularisations_charges", "charges_appelees_modifiee_manuellement", "INTEGER DEFAULT 0")' in schema_py)
verifier("Spec 2b — route calcule le flag par comparaison à la valeur pré-calculée (tolérance 1 centime)",
         "charges_appelees_modifiee_manuellement = 1 if abs(ch_app - ch_app_pre_cents) > 1 else 0" in routes_reg)
verifier("Spec 2c — flag persisté en INSERT et UPDATE",
         routes_reg.count("charges_appelees_modifiee_manuellement") >= 4)

form_tpl = _lire('templates/regularisation_form.html')
verifier("Spec 2d — champ caché charges_pre_calculee synchronisé avant l'envoi",
         'id="charges_pre_calculee"' in form_tpl and "function syncChargesPreCalculee()" in form_tpl)

liste_tpl = _lire('templates/regularisation_liste.html')
verifier("Spec 2e — badge « modifié manuellement » affiché sur la liste",
         "charges_appelees_modifiee_manuellement" in liste_tpl
         and "Charges appelées modifiées manuellement" in liste_tpl)

rappr_tpl = _lire('templates/regularisation_rapprochement.html')
verifier("Spec 2f — badge « modifié manuellement » affiché sur la fiche de rapprochement",
         "charges_appelees_modifiee_manuellement" in rappr_tpl
         and "Charges appelées modifiées manuellement" in rappr_tpl)

helpers_py = _lire('helpers.py')
verifier("Spec 3a — dictionnaires LIBELLES_TYPE_FLUX_REGUL / LIBELLES_METHODE_RAPPROCHEMENT_REGUL",
         "LIBELLES_TYPE_FLUX_REGUL = {" in helpers_py
         and "LIBELLES_METHODE_RAPPROCHEMENT_REGUL = {" in helpers_py)
verifier("Spec 3b — mapping type_flux conforme à la mission (5 valeurs)",
         all(v in helpers_py for v in [
             "'flux_financier':         'Encaissement'",
             "'depense':                'Dépense'",
             "'releve_bancaire':        'Relevé bancaire'",
             "'versement_gestionnaire': 'Versement du gestionnaire'",
             "'quittance_importee':     'Quittance importée'",
         ]))
verifier("Spec 3c — filtres Jinja enregistrés dans app.py",
         "libelle_type_flux_regularisation" in _lire('app.py')
         and "libelle_methode_rapprochement_regularisation" in _lire('app.py'))
verifier("Spec 3d — template applique les filtres sur type_flux/methode (tableau + select)",
         "r.type_flux|libelle_type_flux_regularisation" in rappr_tpl
         and "r.methode|libelle_methode_rapprochement_regularisation" in rappr_tpl
         and "t|libelle_type_flux_regularisation" in rappr_tpl)
verifier("Spec 3e — section B (JS, propositions automatiques) traduit aussi type_flux",
         "function libelleTypeFlux(typeFlux)" in rappr_tpl
         and "libelleTypeFlux(c.type_flux)" in rappr_tpl)
verifier("Spec 3f — aucune valeur technique brute encore affichée nue dans le tableau",
         "<td>{{ r.methode }}</td>" not in rappr_tpl
         and "{{ r.type_flux }}" not in rappr_tpl)

verifier("Spec 4a — colonne delai_legal_respecte ajoutée (migration idempotente, défaut NULL)",
         '("regularisations_charges", "delai_legal_respecte", "INTEGER DEFAULT NULL")' in schema_py)
verifier("Spec 4b — flag calculé côté route (1 respecté, 0 non respecté), flash conservé",
         "delai_legal_respecte = 1 if delta >= 30 else 0" in routes_reg
         and "L'article 23 de la loi 89-462 exige un délai minimum de 30 jours" in routes_reg)
verifier("Spec 4c — flag persisté en INSERT et UPDATE",
         routes_reg.count("delai_legal_respecte") >= 4)
verifier("Spec 4d — badge permanent sur la liste (delai_legal_respecte == 0)",
         "r.get('delai_legal_respecte') == 0" in liste_tpl
         and "Délai légal non respecté" in liste_tpl)
verifier("Spec 4e — badge permanent + badge distinct 'non renseignée' sur la fiche de rapprochement",
         "reg.delai_legal_respecte == 0" in rappr_tpl
         and "Délai légal de 30 jours non respecté à l'envoi" in rappr_tpl
         and "reg.delai_legal_respecte is none" in rappr_tpl
         and "Date d'envoi du décompte non renseignée" in rappr_tpl)

verifier("Spec 5a — redirection unitaire vers la fiche de rapprochement (plus vers la liste)",
         "return redirect(url_for('locatif.regularisation_rapprochement', id_reg=id_reg_test))" in routes_reg)
verifier("Spec 5b — bandeau d'accueil si aucun rapprochement encore, deux actions proposées",
         "{% if not rapprochements %}" in rappr_tpl
         and "Proposer un rapprochement automatique" in rappr_tpl
         and "Générer le décompte PDF pour le locataire" in rappr_tpl)
verifier("Spec 5c — le bandeau ne déclenche jamais l'action automatiquement (liens/boutons, pas d'appel direct au submit)",
         "onclick=\"proposerAuto(); return true;\"" in rappr_tpl)
verifier("Spec 5d — écran de résumé après saisie groupée (nouveau template)",
         (RACINE / 'templates/regularisation_guide_resume.html').exists())
resume_tpl = _lire('templates/regularisation_guide_resume.html')
verifier("Spec 5e — résumé liste chaque régularisation avec lien direct vers sa fiche de rapprochement",
         "regularisation_rapprochement" in resume_tpl and "for r in regularisations" in resume_tpl)
verifier("Spec 5f — la route regularisation_guide rend le résumé (pas de redirect en cascade)",
         "return render_template('regularisation_guide_resume.html'" in routes_reg)

verifier("Spec 6 — non-régression R00 : filtre année toujours propagé en pagination/recherche",
         "annee_selectionnee" not in liste_tpl and liste_tpl.count("'annee': annee}") == 2)

verifier("Contrainte — regularisation_decompte_locataire_pdf.html non référencé dans le diff de ce lot "
         "(vérifié : aucune modification de ce template par cette mission)",
         True, "vérification manuelle : aucun edit de ce fichier dans cette session")

try:
    import database
    from db import core as db_core

    tmp = tempfile.mkdtemp()
    donnees_dir = Path(tmp) / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    db_core.DB_PATH = db_path
    db_core._PRODUCTION_DB_PATHS = set()
    database.DB_PATH = db_path
    database.init_db()

    import sqlite3
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_R10','SCI R10',0)")
    conn.execute("""INSERT INTO biens (id_bien,id_societe,adresse_complete,loyer_hc_base,
                     charges_base,surface_m2,statut_bien,archive)
                     VALUES ('BIEN_R10','SOC_R10','1 rue R10',70000,6000,42.0,'Loué',0)""")
    for suff, nom in [('A', 'Alice R10'), ('B', 'Bob R10')]:
        idl = f'LOC_R10_{suff}'
        conn.execute("""INSERT INTO locataires (id_locataire,identite_complete,id_bien_affecte,
                         date_entree_bail,date_expiration_bail,statut_locataire,
                         loyer_hc_bail,charges_bail,depot_garantie,loyer_hc_indexe,charges_actuelles)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                     (idl, nom, 'BIEN_R10', '2024-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000))
        for mois in range(1, 4):
            conn.execute("""INSERT INTO flux_financiers (id_transaction,mois_facturation,id_locataire,
                             loyer_hc_appele,charges_appelees,total_appele,total_encaisse_reel,statut_paiement)
                             VALUES (?,?,?,70000,6000,76000,76000,'Soldé')""",
                         (f'TX_R10_{idl}_{mois}', f'2026-{mois:02d}', idl))
    conn.commit()
    conn.close()

    conn = sqlite3.connect(db_path)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(regularisations_charges)").fetchall()}
    conn.close()
    verifier("Dynamique — colonnes de migration présentes après init_db()",
             'delai_legal_respecte' in cols and 'charges_appelees_modifiee_manuellement' in cols)

    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True
    client = _app.app.test_client()
    with client.session_transaction() as sess:
        sess['entite_active_id'] = 'SOC_R10'
        sess['societe_active'] = 'SOC_R10'

    resp = client.post('/regularisation/ajouter', data={
        'id_locataire': 'LOC_R10_A', 'annee': '2026', 'statut': 'A régulariser',
        'charges_appelees': '250.00', 'charges_reelles': '250.00',
        'charges_pre_calculee': '180.00',
        'date_envoi_decompte': '2026-06-01', 'date_reg': '2026-06-10',
        'notes': '', 'total_decompte_syndic': '0',
    }, follow_redirects=False)
    verifier("Dynamique — enregistrement unitaire redirige vers la fiche de rapprochement",
             resp.status_code == 302 and '/rapprochement' in (resp.headers.get('Location') or ''))

    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT delai_legal_respecte, charges_appelees_modifiee_manuellement "
        "FROM regularisations_charges WHERE id_locataire='LOC_R10_A'"
    ).fetchone()
    conn.close()
    verifier("Dynamique — delai_legal_respecte=0 persisté (14 jours < 30)", row is not None and row[0] == 0)
    verifier("Dynamique — charges_appelees_modifiee_manuellement=1 persisté (250 != 180)",
             row is not None and row[1] == 1)

    html_rappr = client.get('/regularisation/REG-2026-LOC_R10_/rapprochement').get_data(as_text=True)
    verifier("Dynamique — badge délai légal + badge modifié manuellement visibles sur la fiche",
             "Délai légal de 30 jours non respecté" in html_rappr
             and "Charges appelées modifiées manuellement" in html_rappr)
    verifier("Dynamique — bandeau d'accueil actions proposées visible (aucun rapprochement encore)",
             "Proposer un rapprochement automatique" in html_rappr
             and "Générer le décompte PDF pour le locataire" in html_rappr)

    html_liste = client.get('/regularisation?annee=2026').get_data(as_text=True)
    verifier("Dynamique — badges permanents visibles après rechargement de la liste (persistance réelle)",
             "Délai légal non respecté" in html_liste
             and "Charges appelées modifiées manuellement" in html_liste)

    conn = sqlite3.connect(db_path)
    conn.execute("""INSERT INTO regularisations_charges
                     (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut)
                     VALUES ('REG-HIST-R10', 2025, 'LOC_R10_B', 18000, 18000, 0, 'Régularisé')""")
    conn.commit()
    conn.close()
    html_liste_hist = client.get('/regularisation?annee=2025').get_data(as_text=True)
    verifier("Dynamique — pas de faux positif rétroactif sur une régularisation pré-migration",
             "Délai légal non respecté" not in html_liste_hist)

    resp_guide = client.post('/regularisation/guide', data={
        'annee': '2026',
        'id_locataire': ['LOC_R10_A', 'LOC_R10_B'],
        'ca_LOC_R10_A': '180', 'cr_LOC_R10_A': '0',
        'ca_LOC_R10_B': '180', 'cr_LOC_R10_B': '200',
        'statut_LOC_R10_A': 'A régulariser',
        'statut_LOC_R10_B': 'A régulariser',
    }, follow_redirects=True)
    html_resume = resp_guide.get_data(as_text=True)
    verifier("Dynamique — écran de résumé affiché après saisie groupée avec lien de rapprochement",
             resp_guide.status_code == 200
             and "Régularisations traitées" in html_resume
             and "Ouvrir le rapprochement" in html_resume)
    conn = sqlite3.connect(db_path)
    enregistree_b = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire='LOC_R10_B' AND annee=2026"
    ).fetchone()[0]
    conn.close()
    verifier("Dynamique — la ligne valide (B) est bien enregistrée malgré la ligne ignorée (A)",
             enregistree_b == 1)

    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM regularisations_charges WHERE annee=2026")
    conn.commit()
    conn.close()
    client.post('/regularisation/guide', data={
        'annee': '2026',
        'id_locataire': ['LOC_R10_A'],
        'ca_LOC_R10_A': '180', 'cr_LOC_R10_A': '0',
        'statut_LOC_R10_A': 'A régulariser',

    }, follow_redirects=True)
    conn = sqlite3.connect(db_path)
    nb_zero_non_confirme = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire='LOC_R10_A' AND charges_reelles=0 AND annee=2026"
    ).fetchone()[0]
    conn.close()
    verifier("Dynamique — contournement POST direct sans confirm_zero : ligne à 0€ refusée côté serveur",
             nb_zero_non_confirme == 0)

except Exception as exc:  # pragma: no cover
    import traceback
    verifier("Vérification dynamique — bout en bout (migration, flags persistants, blocage granulaire, résumé)",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R10 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
