"""Documentation retirée de la version publique."""
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
except (AttributeError, ValueError):
    pass

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

RESULTATS = []

def _lire(chemin_relatif):
    return (RACINE / chemin_relatif).read_text(encoding='utf-8')

def verifier(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))

schema_py = _lire('db/schema.py')
verifier("Migration — colonne checklist_conge.origine ajoutée (défaut 'manuel', idempotente)",
         '("checklist_conge", "origine", "TEXT DEFAULT \'manuel\'")' in schema_py)

gestion_py = _lire('db/gestion.py')
verifier("Spec 2a — cocher_etape_conge_auto : coche uniquement une ligne existante non cochée",
         "def cocher_etape_conge_auto(id_locataire, etape):" in gestion_py
         and "if not ligne or ligne['fait']:" in gestion_py
         and "origine = 'auto'" in gestion_py)
verifier("Spec 2b — libellé non canonique refusé (garde-fou faute de frappe)",
         "if etape not in ETAPES_CONGE:" in gestion_py)
verifier("Spec 2c — synchroniser_checklist_edl_sortie coche « État des lieux de sortie réalisé »",
         "def synchroniser_checklist_edl_sortie(id_locataire):" in gestion_py
         and "'État des lieux de sortie réalisé'" in gestion_py)
verifier("Spec 2d — synchroniser_checklist_dg_restitue coche STC + DG restitué",
         "def synchroniser_checklist_dg_restitue(id_locataire):" in gestion_py
         and "'Solde de tout compte calculé'" in gestion_py
         and "'Dépôt de garantie restitué'" in gestion_py)
verifier("Spec 2e — cochage auto journalisé distinctement (est_automatique=1, R05)",
         gestion_py.count("est_automatique=1") >= 2)
verifier("Spec 2f — toggle_etape_conge (action manuelle) repasse origine='manuel' (réversibilité D3)",
         "SET fait = ?, date_fait = CASE WHEN ? = 1 THEN date('now') ELSE '' END,\n            origine = 'manuel'" in gestion_py)

edl_py = _lire('routes/edl.py')
verifier("Spec 2g — edl_valider appelle la synchro uniquement si type_edl == 'Sortie'",
         "if (edl.get('type_edl') or '') == 'Sortie' and edl.get('id_locataire'):" in edl_py
         and "synchroniser_checklist_edl_sortie(edl['id_locataire'])" in edl_py)

dg_py = _lire('routes/locatif/dg.py')
verifier("Spec 2h — dg_restitution appelle la synchro uniquement si statut == 'Restitué'",
         "if statut == 'Restitué':" in dg_py
         and "synchroniser_checklist_dg_restitue(id_locataire)" in dg_py)

conge_tpl = _lire('templates/conge_detail.html')
verifier("Spec 2i — distinction visuelle coche auto vs manuelle (badge 'auto' sur origine=='auto')",
         "etape.get('origine') == 'auto'" in conge_tpl and "bi-robot me-1" in conge_tpl)

verifier("Spec 3a — helper serveur _confirmation_forfait_requise (source='fallback' + montant ~ forfait a +/-1 euro)",
         "def _confirmation_forfait_requise(id_locataire, deductions_cents):" in dg_py
         and "retenues.get('source') != 'fallback'" in dg_py
         and "abs(int(deductions_cents) - forfait) <= 100" in dg_py)
verifier("Spec 3b — contrôle serveur bloquant si case forfait requise et non cochée",
         "if _confirmation_forfait_requise(id_locataire, deductions)" in dg_py
         and "f.get('confirmation_forfait_dg') != '1'" in dg_py)
form_tpl = _lire('templates/dg_restitution_form.html')
verifier("Spec 3c — case de confirmation forfait affichée si fallback + dégradations",
         "retenues_auto.source == 'fallback'" in form_tpl
         and 'name="confirmation_forfait_dg"' in form_tpl
         and "non basé sur un devis réel" in form_tpl)
verifier("Spec 3d — JS désactive le bouton d'enregistrement tant que la case n'est pas cochée",
         "btnEnregistrerDG" in form_tpl
         and "btnEnregistrer.disabled = requiseEtNonCochee" in form_tpl
         and "Math.abs(ded - forfaitEuros) <= 1.0" in form_tpl)

verifier("Spec 4a — helper edl_entree_validee_existe (EDL entrée Validé/Signé)",
         "def edl_entree_validee_existe(id_locataire, id_bien):" in gestion_py
         and "type_edl = 'Entree'" in gestion_py)
verifier("Spec 4b — edl_liste enrichit chaque EDL sortie validé avec comparaison_possible",
         "e['comparaison_possible'] = (" in edl_py
         and "edl_entree_validee_existe(e['id_locataire'], id_bien)" in edl_py)
liste_edl_tpl = _lire('templates/edl_liste.html')
verifier("Spec 4c — bouton « Comparer avec l'entrée » actif si comparaison possible, grisé sinon",
         "Comparer avec l'entrée" in liste_edl_tpl
         and "edl.edl_comparer" in liste_edl_tpl
         and "Aucun état des lieux d'entrée validé" in liste_edl_tpl)

verifier("Spec 5a — _rendre_form_dg factorisé avec valeurs_soumises (re-render, pas redirect)",
         "def _rendre_form_dg(loc, id_locataire, valeurs_soumises=None):" in dg_py
         and "valeurs_soumises=valeurs_soumises" in dg_py)
verifier("Spec 5b — les 2 contrôles bloquants ré-affichent le formulaire pré-rempli (plus de redirect)",
         dg_py.count("return _rendre_form_dg(loc, id_locataire, valeurs_soumises)") >= 3
         and "return redirect(url_for('locatif.dg_restitution', id_locataire=id_locataire))" not in dg_py)
verifier("Spec 5c — template pré-remplit depuis valeurs_soumises en priorité",
         "{% if valeurs_soumises %}{{ valeurs_soumises.montant_dg }}" in form_tpl
         and "valeurs_soumises.deductions" in form_tpl
         and "valeurs_soumises.motif_deductions" in form_tpl
         and "valeurs_soumises.date_remise_cles" in form_tpl)

verifier("Spec 1a — get_timeline_sortie couvre congé → EDL → comparaison → DG → restitution",
         "def get_timeline_sortie(id_locataire, loc):" in gestion_py
         and "'Congé reçu'" in gestion_py and "'Comparaison'" in gestion_py
         and "'DG restitué'" in gestion_py)
verifier("Spec 1b — macro de timeline partagée (gabarit visuel unique)",
         (RACINE / 'templates/_timeline_sortie.html').exists())
macro_tpl = _lire('templates/_timeline_sortie.html')
verifier("Spec 1c — étapes cliquables via url_for(endpoint, **params)",
         "url_for(step.endpoint, **step.params)" in macro_tpl)
verifier("Spec 1d — conge_detail ET dg_restitution_form utilisent la macro partagée",
         "_timeline_sortie.html" in conge_tpl and "_timeline_sortie.html" in form_tpl)
verifier("Spec 1e — bouton « Traiter le dépôt de garantie » sur conge_detail (sortie enregistrée)",
         "Traiter le dépôt de garantie" in conge_tpl
         and "if sortie_enregistree" in conge_tpl)
verifier("Spec 1f — ancienne _get_timeline_dg supprimée (pas deux constructeurs divergents)",
         "def _get_timeline_dg(" not in dg_py)

verifier("Spec 6a — dg_liste construit dg_urgents trié par urgence (seuil 15 j harmonisé)",
         "SEUIL_URGENCE_JOURS = 15" in dg_py
         and "dg_urgents = sorted(" in dg_py)
liste_dg_tpl = _lire('templates/dg_liste.html')
verifier("Spec 6b — bandeau prioritaire en tête de dg_liste (dépassé/imminent/non calculable)",
         "dépôt(s) de garantie à restituer en priorité" in liste_dg_tpl
         and "if dg_urgents" in liste_dg_tpl)
verifier("Spec 6c — libellé explicite « Délai non calculable » (plus de badge gris passif)",
         "Délai non calculable" in liste_dg_tpl
         and 'badge bg-secondary">Délai inconnu' not in liste_dg_tpl)
verifier("Spec 6d — palette d'urgence harmonisée avec conges_liste (dépassé=dark, ≤15j=danger)",
         "l.jours_restants <= 15" in liste_dg_tpl
         and "bg-danger" in liste_dg_tpl)
verifier("Spec 6e — file « À traiter » : alertes DG déjà remontées (get_toutes_alertes, lien /dg)",
         "get_alertes_dg_delai(jours_horizon=30" in _lire('db/alertes.py')
         and "lien='/dg'" in _lire('db/alertes.py'),
         "réutilisation de l'existant R15/alertes — non refait par R11")

edl_detail_tpl = _lire('templates/edl_detail.html')
verifier("Bug EDL — form de validation sorti du form de sauvegarde (association via form=)",
         'button type="submit" form="formValiderEdl"' in edl_detail_tpl
         and 'id="formValiderEdl"' in edl_detail_tpl)
import re as _re_static
verifier("Bug EDL — plus de <form action=edl_valider> imbriqué dans le form principal",
         len(_re_static.findall(r'<form\s', edl_detail_tpl)) == edl_detail_tpl.count("</form>")
         and 'class="d-inline ms-auto"' not in edl_detail_tpl)

verifier("Contrainte — _calc_date_limite_dg (délai légal) non modifié dans sa signature",
         "def _calc_date_limite_dg(date_remise_cles_str, presence_degradations):" in dg_py)
verifier("Contrainte — modal R04 (confirmation statut Restitué) préservé",
         "modalConfirmerRestitutionDG" in form_tpl
         and "if (statutSelect.value !== 'Restitué') return;" in form_tpl)
verifier("Contrainte — garde-fou R02 (pénalité bloquante) préservé",
         "log_exception_visible" in dg_py and "confirmer_sans_penalite" in dg_py)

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
    from datetime import date, timedelta
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_R11','SCI R11',0)")
    conn.execute("""INSERT INTO biens (id_bien,id_societe,adresse_complete,loyer_hc_base,
                     charges_base,surface_m2,statut_bien,archive)
                     VALUES ('BIEN_R11','SOC_R11','1 rue R11',60000,5000,40.0,'Loué',0)""")

    conn.execute("""INSERT INTO locataires (id_locataire,identite_complete,id_bien_affecte,
                     date_entree_bail,date_expiration_bail,statut_locataire,
                     loyer_hc_bail,charges_bail,depot_garantie,loyer_hc_indexe)
                     VALUES ('LOC_R11','Alice R11','BIEN_R11','2024-01-01','2026-01-01','Sorti',
                             60000,5000,120000,60000)""")
    conn.execute("UPDATE locataires SET date_conge_locataire='2025-10-01' WHERE id_locataire='LOC_R11'")
    conn.commit()
    conn.close()

    conn = sqlite3.connect(db_path)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(checklist_conge)").fetchall()}
    conn.close()
    verifier("Dynamique — colonne checklist_conge.origine présente après init_db()", 'origine' in cols)

    conn = sqlite3.connect(db_path)
    import db.gestion as _g
    conn.close()
    _g.initialiser_checklist_conge('LOC_R11')
    conn = sqlite3.connect(db_path)
    origines = {row[0] for row in conn.execute(
        "SELECT origine FROM checklist_conge WHERE id_locataire='LOC_R11'").fetchall()}
    conn.close()
    verifier("Dynamique — checklist initialisée : toutes les lignes origine='manuel' par défaut",
             origines == {'manuel'})

    conn = sqlite3.connect(db_path)
    conn.execute("""INSERT INTO etats_lieux (id_edl,id_locataire,id_bien,type_edl,date_edl,statut,archive)
                     VALUES (901,'LOC_R11','BIEN_R11','Sortie','2025-12-15','Brouillon',0)""")
    conn.commit()
    conn.close()
    _g.synchroniser_checklist_edl_sortie('LOC_R11')
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT fait, origine FROM checklist_conge "
        "WHERE id_locataire='LOC_R11' AND etape='État des lieux de sortie réalisé'").fetchone()
    conn.close()
    verifier("Dynamique — EDL sortie validé coche automatiquement l'étape (fait=1, origine='auto')",
             row is not None and row[0] == 1 and row[1] == 'auto')

    conn = sqlite3.connect(db_path)
    id_etape = conn.execute(
        "SELECT id FROM checklist_conge WHERE id_locataire='LOC_R11' "
        "AND etape='État des lieux de sortie réalisé'").fetchone()[0]
    conn.close()
    _g.toggle_etape_conge(id_etape, 0)
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT fait, origine FROM checklist_conge WHERE id=?", (id_etape,)).fetchone()

    edl_statut = conn.execute("SELECT statut FROM etats_lieux WHERE id_edl=901").fetchone()[0]
    conn.close()
    verifier("Dynamique — décochage manuel réversible (fait=0) sans blocage, origine='manuel'",
             row is not None and row[0] == 0 and row[1] == 'manuel')
    verifier("Dynamique — synchro à sens unique : décocher la checklist ne modifie pas etats_lieux",
             edl_statut == 'Brouillon')

    _g.synchroniser_checklist_dg_restitue('LOC_R11')
    conn = sqlite3.connect(db_path)
    faites = {row[0] for row in conn.execute(
        "SELECT etape FROM checklist_conge WHERE id_locataire='LOC_R11' "
        "AND fait=1 AND origine='auto'").fetchall()}
    conn.close()
    verifier("Dynamique — DG restitué coche « Solde de tout compte calculé » + « Dépôt de garantie restitué »",
             {'Solde de tout compte calculé', 'Dépôt de garantie restitué'} <= faites)

    from routes.locatif.dg import _calc_date_limite_dg
    d_sans_deg = _calc_date_limite_dg('2026-01-15', 0)
    d_avec_deg = _calc_date_limite_dg('2026-01-15', 1)
    verifier("Dynamique — délai légal 1 mois si EDL conforme (pas de dégradation)",
             d_sans_deg is not None and d_sans_deg.isoformat() == '2026-02-15')
    verifier("Dynamique — délai légal 2 mois si dégradations constatées",
             d_avec_deg is not None and d_avec_deg.isoformat() == '2026-03-15')

    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True
    client = _app.app.test_client()
    with client.session_transaction() as sess:
        sess['entite_active_id'] = 'SOC_R11'
        sess['societe_active'] = 'SOC_R11'

    resp = client.post('/dg/LOC_R11', data={
        'montant_dg': '1200.00', 'deductions': '150.00',
        'motif_deductions': 'Test motif conservé', 'statut': 'En cours',
        'notes': 'Note conservée', 'date_restitution': '2026-02-01',

    }, follow_redirects=False)
    html = resp.get_data(as_text=True)
    verifier("Dynamique — erreur date remise clés : formulaire ré-affiché (200, pas 302)",
             resp.status_code == 200)
    verifier("Dynamique — saisie conservée après erreur (montant, déductions, motif, notes)",
             'value="1200.00"' in html and 'value="150.00"' in html
             and 'Test motif conservé' in html and 'Note conservée' in html)

    resp2 = client.post('/dg/LOC_R11', data={
        'montant_dg': '1000.00', 'deductions': '0',
        'motif_deductions': '', 'statut': 'En cours', 'notes': '',
        'date_remise_cles': '2026-01-15', 'date_restitution': '2026-02-01',

    }, follow_redirects=False)

    verifier("Dynamique — POST nominal (déductions=0) accepté → redirection 302 vers /dg",
             resp2.status_code == 302 and '/dg' in (resp2.headers.get('Location') or ''))

    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM restitutions_dg WHERE id_locataire='LOC_R11'")
    conn.execute("UPDATE checklist_conge SET fait=0, origine='manuel', date_fait='' "
                 "WHERE id_locataire='LOC_R11'")
    conn.commit()
    conn.close()
    client.post('/dg/LOC_R11', data={
        'montant_dg': '1200.00', 'deductions': '0', 'motif_deductions': '',
        'statut': 'Restitué', 'notes': '', 'confirmation_restitution_dg': '1',
        'date_remise_cles': '2026-01-15', 'date_restitution': '2026-02-01',
    }, follow_redirects=False)
    conn = sqlite3.connect(db_path)
    nb_auto = conn.execute(
        "SELECT COUNT(*) FROM checklist_conge WHERE id_locataire='LOC_R11' "
        "AND fait=1 AND origine='auto' AND etape IN "
        "('Solde de tout compte calculé','Dépôt de garantie restitué')").fetchone()[0]
    conn.close()
    verifier("Dynamique — route dg_restitution (statut Restitué) coche les 2 étapes DG en base",
             nb_auto == 2)

    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM restitutions_dg WHERE id_locataire='LOC_R11'")
    conn.execute("UPDATE checklist_conge SET fait=0, origine='manuel', date_fait='' "
                 "WHERE id_locataire='LOC_R11'")
    conn.commit()
    conn.close()
    client.post('/dg/LOC_R11', data={
        'montant_dg': '1200.00', 'deductions': '0', 'motif_deductions': '',
        'statut': 'En cours', 'notes': '',
        'date_remise_cles': '2026-01-15', 'date_restitution': '2026-02-01',
    }, follow_redirects=False)
    conn = sqlite3.connect(db_path)
    nb_coche = conn.execute(
        "SELECT COUNT(*) FROM checklist_conge WHERE id_locataire='LOC_R11' "
        "AND fait=1 AND etape IN "
        "('Solde de tout compte calculé','Dépôt de garantie restitué')").fetchone()[0]
    conn.close()
    verifier("Dynamique — statut « En cours » ne coche PAS les étapes DG (comportement inchangé)",
             nb_coche == 0)

    import routes.locatif.dg as _dgmod
    _orig_retenues = _dgmod.get_retenues_dg_auto
    _dgmod.get_retenues_dg_auto = lambda idl: {
        'source': 'fallback', 'nb_degradations_nouvelles': 2,
        'retenue_degradations': 10000, 'total_retenues': 10000,
        'dg_initial': 120000, 'retenue_loyers': 0, 'degradations_detail': [],
    }
    try:
        conn = sqlite3.connect(db_path)
        conn.execute("DELETE FROM restitutions_dg WHERE id_locataire='LOC_R11'")
        conn.commit(); conn.close()

        r_bloq = client.post('/dg/LOC_R11', data={
            'montant_dg': '1200.00', 'deductions': '100.00', 'motif_deductions': '',
            'statut': 'En cours', 'notes': '',
            'date_remise_cles': '2026-01-15', 'date_restitution': '2026-02-01',
        }, follow_redirects=False)
        conn = sqlite3.connect(db_path)
        nb_refuse = conn.execute(
            "SELECT COUNT(*) FROM restitutions_dg WHERE id_locataire='LOC_R11'").fetchone()[0]
        conn.close()
        verifier("Dynamique — forfait non confirmé (case décochée) : enregistrement refusé côté serveur (200, rien en base)",
                 r_bloq.status_code == 200 and nb_refuse == 0)

        r_ok = client.post('/dg/LOC_R11', data={
            'montant_dg': '1200.00', 'deductions': '100.00', 'motif_deductions': '',
            'statut': 'En cours', 'notes': '', 'confirmation_forfait_dg': '1',
            'date_remise_cles': '2026-01-15', 'date_restitution': '2026-02-01',
        }, follow_redirects=False)
        conn = sqlite3.connect(db_path)
        nb_ok = conn.execute(
            "SELECT COUNT(*) FROM restitutions_dg WHERE id_locataire='LOC_R11'").fetchone()[0]
        conn.close()
        verifier("Dynamique — forfait confirmé (case cochée) : enregistrement accepté (302, ligne créée)",
                 r_ok.status_code == 302 and nb_ok == 1)

        conn = sqlite3.connect(db_path)
        conn.execute("DELETE FROM restitutions_dg WHERE id_locataire='LOC_R11'")
        conn.commit(); conn.close()
        r_arb = client.post('/dg/LOC_R11', data={
            'montant_dg': '1200.00', 'deductions': '150.00', 'motif_deductions': 'Devis réel',
            'statut': 'En cours', 'notes': '',
            'date_remise_cles': '2026-01-15', 'date_restitution': '2026-02-01',
        }, follow_redirects=False)
        conn = sqlite3.connect(db_path)
        nb_arb = conn.execute(
            "SELECT COUNT(*) FROM restitutions_dg WHERE id_locataire='LOC_R11'").fetchone()[0]
        conn.close()
        verifier("Dynamique — montant arbitré (≠ forfait) : case forfait non requise, enregistrement accepté",
                 r_arb.status_code == 302 and nb_arb == 1)
    finally:
        _dgmod.get_retenues_dg_auto = _orig_retenues

    for url, label in [
        ('/conges/LOC_R11', 'conge_detail'),
        ('/dg', 'dg_liste'),
        ('/dg/LOC_R11', 'dg_restitution_form'),
        ('/bien/BIEN_R11/edl', 'edl_liste'),
    ]:
        r = client.get(url)
        verifier(f"Dynamique — {label} rend sans erreur (HTTP 200)", r.status_code == 200,
                 f"status={r.status_code}")

    html_conge = client.get('/conges/LOC_R11').get_data(as_text=True)
    verifier("Dynamique — conge_detail affiche la timeline + bouton « Traiter le dépôt de garantie »",
             'Parcours de sortie' in html_conge and 'Traiter le dépôt de garantie' in html_conge)

    import re as _re
    html_edl = client.get('/edl/901').get_data(as_text=True)
    _events = sorted(
        [(m.start(), 'o') for m in _re.finditer(r'<form\b', html_edl)]
        + [(m.start(), 'c') for m in _re.finditer(r'</form>', html_edl)]
    )
    _depth = 0
    _maxdepth = 0
    for _pos, _t in _events:
        _depth += 1 if _t == 'o' else -1
        _maxdepth = max(_maxdepth, _depth)
    verifier("Dynamique — edl_detail : aucun formulaire imbriqué (profondeur <form> = 1)",
             html_edl and _maxdepth == 1,
             f"profondeur max observée = {_maxdepth}")

except Exception as exc:  # pragma: no cover
    import traceback
    verifier("Vérification dynamique — bout en bout (cochage auto, ré-affichage, délais, rendu)",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R11 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
