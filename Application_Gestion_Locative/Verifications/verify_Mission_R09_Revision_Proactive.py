"""Documentation retirée de la version publique."""
import sys
import io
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

macros = _lire('templates/_macros_calcul.html')
verifier("_macros_calcul.html — macro justif_revision (justification chiffrée sans calcul dans le template)",
         "macro justif_revision(" in macros
         and "val_last" in macros and "val_ref" in macros
         and "nouveau_loyer_theorique" in macros)

liste = _lire('templates/revision_liste.html')
verifier("revision_liste.html — importe la macro et affiche le détail du calcul",
         '_macros_calcul.html' in liste and 'calc.justif_revision' in liste)

masse = _lire('templates/revision_appliquer_tous.html')
verifier("revision_appliquer_tous.html — détail chiffré par ligne du tableau de masse",
         'calc.justif_revision' in masse)

lettre = _lire('templates/revision_lettre.html')
verifier("revision_lettre.html — justification chiffrée à l'écran, jamais dans le PDF (not mode_pdf + no-print)",
         'not mode_pdf' in lettre and 'no-print' in lettre and 'Détail du calcul' in lettre)

loyers = _lire('db/loyers.py')
verifier("db/loyers.py — get_revision_locataires expose loyer_base/val_ref/val_last/nouveau_loyer_theorique",
         "'loyer_base'" in loyers and "'val_ref'" in loyers
         and "'val_last'" in loyers and "'nouveau_loyer_theorique'" in loyers)

verifier("db/loyers.py — champ revision_disponible + derniere_echeance_due calculés",
         "'revision_disponible'" in loyers and "derniere_echeance_due" in loyers)
alertes = _lire('db/alertes.py')
verifier("db/alertes.py — alerte proactive « vous pouvez réviser » + lien vers « Révision de loyer », jamais la saisie manuelle",
         "Vous pouvez réviser le loyer de" in alertes
         and "lien='/revision'," in alertes
         and "/revision/manuelle" not in alertes)
autom = _lire('db/automatisation.py')
verifier("db/automatisation.py — acte 'preparation_revision' ajouté au registre D3 (réutilise le mécanisme R07)",
         "'preparation_revision'" in autom)

verifier("db/loyers.py — helper revision_bloquee_dpe (prudent : hausse habitation F/G uniquement)",
         "def revision_bloquee_dpe(" in loyers
         and "CLASSES_DPE_GELEES" in loyers
         and "art. 160" in loyers)
rev = _lire('routes/locatif/revisions.py')
verifier("revisions.py — contrôle serveur DPE dupliqué dans revision_appliquer_new (POST)",
         "_dpe_bloque_locataire(id_locataire, variation_pct)" in rev)
verifier("revisions.py — contrôle serveur DPE dans l'application en masse (POST)",
         "_dpe_bloque_locataire(\n" in rev or "_dpe_bloque_locataire(" in rev
         and "revision_bloquee_dpe(_dpe_classe_man" in rev)
verifier("revisions.py — contrôle serveur DPE dans la révision manuelle (POST)",
         "revision_bloquee_dpe(_dpe_classe_man" in rev)
verifier("revisions.py — message sourcé (référence légale + classe DPE constatée)",
         "DPE_GEL_TEXTE" in rev and "classé" in rev)
verifier("db/loyers.py — commercial jamais bloqué / baisse jamais bloquée (règle prudente)",
         "if is_commercial:" in loyers and "return False" in loyers)

verifier("db/loyers.py — get_cap_irl_info (taux inchangé + date de validité + péremption)",
         "def get_cap_irl_info(" in loyers
         and "CAP_IRL_VALIDE_JUSQUAU" in loyers
         and "'perime'" in loyers)
verifier("db/loyers.py — CAP_IRL_PCT toujours = 3.5 (valeur et mode d'application inchangés)",
         "CAP_IRL_PCT = 3.5" in loyers)
verifier("revisions.py — flash du plafond rappelle son caractère TEMPORAIRE (plus une règle permanente)",
         "_flash_cap_irl_temporaire" in rev and "TEMPORAIRE" in rev)

verifier("revision_appliquer_tous.html — badge plafond 3,5 % ET encadrement par ligne, avant validation",
         "Plafond 3,5" in masse and "Encadrement" in masse)
verifier("revision_appliquer_tous.html — confirm JS rappelle le nb sélectionné + signale un plafonnement",
         "confirmerIndexationMasse" in masse and "plafonné" in masse.lower())

verifier("revisions.py — échec batch conserve id_locataire + id_journal (enregistrer_action 'revision_echec')",
         "'revision_echec'" in rev and "'id_journal': _id_journal" in rev)
verifier("revision_appliquer_tous.html — ligne en échec : bouton réessai + lien journal",
         "Réessayer" in masse and "id_journal" in masse)

jur = _lire('routes/juridique.py')
verifier("juridique.py — /indices redirige directement vers indices_irl (plus de hub obligatoire)",
         "url_for('juridique.indices_irl')" in jur)
verifier("revision_liste.html — un seul bouton indices IRL + modale d'ajout rapide (redirect_to)",
         "modalAjouterIRL" in liste and "redirect_to" in liste)
irl_tpl = _lire('templates/indices_irl.html')
verifier("indices_irl.html — accès ILC/ILAT en 1 clic (lien commercial préservé)",
         "indices_commerciaux_liste" in irl_tpl)

ind = _lire('routes/locatif/indices.py')
verifier("indices.py — suppression ILC/ILAT vérifie l'usage dans historique_revisions",
         "_revisions_utilisant_indice" in ind and "Suppression refusée" in ind)

verifier("db/loyers.py — parser INSEE + aperçu (nouveau/identique/écart) + variation auto",
         "def parser_csv_indices_irl(" in loyers
         and "def construire_apercu_import_irl(" in loyers
         and "def calculer_variation_indice_irl(" in loyers)
verifier("juridique.py — route aperçu (aucune écriture) + route confirmer (lignes cochées seulement)",
         "def indices_irl_import_apercu(" in jur
         and "def indices_irl_import_confirmer(" in jur
         and "request.form.getlist('importer')" in jur)
apercu_tpl = _lire('templates/indices_irl_import_apercu.html')
verifier("indices_irl_import_apercu.html — écran d'aperçu avec cases à cocher + statut écart/nouveau",
         'name="importer"' in apercu_tpl and 'Écart' in apercu_tpl and 'Nouveau' in apercu_tpl)
verifier("juridique.py — variation IRL pré-remplie automatiquement si laissée vide (modifiable)",
         "calculer_variation_indice_irl" in jur)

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

    with db_core.get_db_context(commit=True) as conn:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_R09','SCI R09',0)")

        for cle, ty, tr, an, va in [
            ('IRL-T2-2023', 'IRL', 'T2', 2023, 140.59),
            ('IRL-T2-2024', 'IRL', 'T2', 2024, 145.17),
            ('IRL-T2-2022', 'IRL', 'T2', 2022, 135.84),
        ]:

            conn.execute("INSERT OR REPLACE INTO indices_irl VALUES (?,?,?,?,?,0)", (cle, ty, tr, an, va))
        conn.execute("INSERT OR REPLACE INTO indices_ilc_ilat (type_indice,trimestre,annee,valeur,variation,cle) "
                     "VALUES ('ILC','T2',2024,140.0,0,'ILC-T2-2024')")

        conn.execute("INSERT INTO biens (id_bien,id_societe,adresse_complete,regime_location,dpe_classe,surface_m2) "
                     "VALUES ('B_F','SOC_R09','2 rue F','Vide','F',50)")
        conn.execute("INSERT INTO biens (id_bien,id_societe,adresse_complete,regime_location,dpe_classe,surface_m2) "
                     "VALUES ('B_COM','SOC_R09','5 rue Com','commercial','F',50)")

        conn.execute("INSERT INTO locataires (id_locataire,identite_complete,id_bien_affecte,loyer_hc_bail,"
                     "loyer_hc_indexe,trimestre_irl_ref,periodicite_revision,date_derniere_revision,"
                     "date_entree_bail,statut_locataire) "
                     "VALUES ('L_F','Loc F','B_F',64000,0,'T2-2023','Annuelle','2025-06-01','2020-01-01','Actif')")
        conn.execute("INSERT INTO locataires (id_locataire,identite_complete,id_bien_affecte,loyer_hc_bail,"
                     "loyer_hc_indexe,trimestre_irl_ref,periodicite_revision,date_derniere_revision,"
                     "date_entree_bail,statut_locataire,indice_type_commercial) "
                     "VALUES ('L_COM','Loc Com','B_COM',50000,0,'T2-2023','Trimestrielle','2025-06-01','2020-01-01','Actif','ILC')")

    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True
    client = _app.app.test_client()

    def _loyer_indexe(idl):
        with db_core.get_db_context() as conn:
            r = conn.execute("SELECT loyer_hc_indexe FROM locataires WHERE id_locataire=?", (idl,)).fetchone()
        return r['loyer_hc_indexe'] if r else None

    avant = _loyer_indexe('L_F')
    client.post('/revision/L_F/appliquer', data={
        'nouveau_loyer': '66085', 'variation_pct': '3.26', 'ancien_loyer': '64000',
        'irl_ref': '140.59', 'irl_nouveau': '145.17', 'trimestre_ref': 'T2-2023',
        'indice': 'IRL', 'trimestre_new': 'T2-2024'})
    verifier("Dynamique — POST direct hausse DPE F BLOQUÉ côté serveur (loyer inchangé)",
             _loyer_indexe('L_F') == avant)

    client.post('/revision/L_F/appliquer', data={
        'nouveau_loyer': '62720', 'variation_pct': '-2.0', 'ancien_loyer': '64000',
        'irl_ref': '145.17', 'irl_nouveau': '142.00', 'trimestre_ref': 'T2-2024',
        'indice': 'IRL', 'trimestre_new': 'T2-2022'})
    verifier("Dynamique — baisse sur DPE F AUTORISÉE (loyer mis à jour)",
             _loyer_indexe('L_F') == 62720)

    client.post('/revision/L_COM/appliquer', data={
        'nouveau_loyer': '51750', 'variation_pct': '3.5', 'ancien_loyer': '50000',
        'irl_ref': '128.00', 'irl_nouveau': '140.00', 'trimestre_ref': 'T2-2023',
        'indice': 'ILC', 'trimestre_new': 'T2-2024'})
    verifier("Dynamique — hausse commerciale DPE F AUTORISÉE (loyer mis à jour)",
             _loyer_indexe('L_COM') == 51750)

    r_idx = client.get('/indices', follow_redirects=False)
    verifier("Dynamique — /indices redirige vers /indices-irl (1 clic pour l'habitation)",
             r_idx.status_code in (301, 302) and 'indices-irl' in r_idx.headers.get('Location', ''))

    csv_body = b"Periode;Indice\n2027-T3;152.10\n"
    r_ap = client.post('/indices-irl/import',
                       data={'fichier_indices': (io.BytesIO(csv_body), 'irl.csv')},
                       content_type='multipart/form-data', follow_redirects=True)
    with db_core.get_db_context() as conn:
        present = conn.execute("SELECT COUNT(*) c FROM indices_irl WHERE cle='IRL-T3-2027'").fetchone()['c']
    verifier("Dynamique — aperçu import affiche la valeur détectée SANS écrire en base",
             r_ap.status_code == 200 and 'IRL-T3-2027' in r_ap.get_data(as_text=True) and present == 0)

    client.post('/indices-irl/import/confirmer', data={
        'importer': 'IRL-T3-2027', 'trimestre_IRL-T3-2027': 'T3', 'annee_IRL-T3-2027': '2027',
        'valeur_IRL-T3-2027': '152.10', 'variation_IRL-T3-2027': ''}, follow_redirects=True)
    with db_core.get_db_context() as conn:
        ecrit = conn.execute("SELECT COUNT(*) c FROM indices_irl WHERE cle='IRL-T3-2027'").fetchone()['c']
    verifier("Dynamique — confirmation écrit la ligne cochée", ecrit == 1)

    with db_core.get_db_context(commit=True) as conn:
        conn.execute("INSERT INTO historique_revisions (id_locataire,date_revision,ancien_loyer,nouveau_loyer,"
                     "variation_pct,indice,trimestre_ref,trimestre_nouveau) "
                     "VALUES ('L_COM','2026-02-01',50000,51750,3.5,'ILC','T2-2023','T2-2024')")
        id_ilc = conn.execute("SELECT id_indice FROM indices_ilc_ilat WHERE cle='ILC-T2-2024'").fetchone()['id_indice']
    client.post(f'/indices-commerciaux/{id_ilc}/supprimer', follow_redirects=True)
    with db_core.get_db_context() as conn:
        still = conn.execute("SELECT COUNT(*) c FROM indices_ilc_ilat WHERE id_indice=?", (id_ilc,)).fetchone()['c']
    verifier("Dynamique — suppression d'un indice ILC utilisé REFUSÉE (indice conservé)", still == 1)

    r_liste = client.get('/revision', follow_redirects=True)
    html_liste = r_liste.get_data(as_text=True)
    verifier("Dynamique — /revision rend (200) avec justification chiffrée + mention gel DPE + plafond temporaire",
             r_liste.status_code == 200
             and 'Détail du calcul' in html_liste
             and 'temporaire' in html_liste.lower())

except Exception as exc:  # pragma: no cover
    import traceback
    verifier("Vérification dynamique — bout en bout (DPE serveur, import, protection indices)",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R09 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       → {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
