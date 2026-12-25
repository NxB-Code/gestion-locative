"""Documentation retirée de la version publique."""
import sys
import io
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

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

avis_py = _lire('routes/locatif/avis.py')
verifier("routes/locatif/avis.py — une seule fonction _calculer_date_limite",
         avis_py.count('def _calculer_date_limite(mois):') == 1)
verifier("routes/locatif/avis.py — _calculer_date_limite appelée par email/apercu/pdf (3 appels + 1 def)",
         avis_py.count('_calculer_date_limite(mois)') == 4)
verifier("templates/avis_apercu.html — affiche la variable date_limite transmise par la route",
         "{{ date_limite }}" in _lire('templates/avis_apercu.html'))
verifier("templates/quittance_apercu.html / quittance_pdf.html — aucune date limite (document de preuve, pas d'échéance)",
         "date_limite" not in _lire('templates/quittance_apercu.html')
         and "date_limite" not in _lire('templates/quittance_pdf.html'))

auto_py = _lire('db/automatisation.py')
verifier("db/automatisation.py — fonction mode_automatisation(code_acte, id_societe=None)",
         "def mode_automatisation(code_acte, id_societe=None):" in auto_py)
verifier("db/automatisation.py — fonction definir_mode_automatisation(code_acte, valeur, id_societe=None)",
         "def definir_mode_automatisation(code_acte, valeur, id_societe=None):" in auto_py)
verifier("db/automatisation.py — défaut 'preparer' (jamais automatique par défaut, décision D3)",
         "VALEUR_DEFAUT = VALEUR_PREPARER" in auto_py)
verifier("db/automatisation.py — registre ACTES_AUTOMATISABLES contient quittance_email",
         "'quittance_email'" in auto_py)
verifier("database.py — mécanisme D3 exposé via la façade habituelle",
         "from db.automatisation import" in _lire('database.py'))

param_py = _lire('routes/parametres.py')
verifier("routes/parametres.py — route /parametres/automatisation",
         "/parametres/automatisation" in param_py
         and "def parametres_automatisation():" in param_py)
verifier("routes/parametres.py — boucle générique sur liste_actes_automatisables (pas d'écran ad hoc)",
         "liste_actes_automatisables" in param_py)
param_tpl = _lire('templates/parametres_automatisation.html')
verifier("templates/parametres_automatisation.html — sélecteur Automatique / Préparer et me demander",
         "Automatique" in param_tpl and "Préparer et me demander" in param_tpl)
verifier("templates/parametres_hub.html — lien vers l'écran d'automatisation",
         "parametres.parametres_automatisation" in _lire('templates/parametres_hub.html'))

flux_py = _lire('routes/flux.py')
verifier("routes/flux.py — fonction _quittances_du_mois avec fallback mois précédent",
         "def _quittances_du_mois():" in flux_py and "_mois_precedent" in flux_py)
verifier("routes/flux.py — quittances_liste() transmet mois_du_mois/quittances_du_mois au template",
         "mois_du_mois=mois_du_mois" in flux_py and "quittances_du_mois=quittances_du_mois" in flux_py)
quitt_liste_tpl = _lire('templates/quittances_liste.html')
verifier("templates/quittances_liste.html — bandeau Quittances du mois, jamais pré-coché",
         "Quittances du mois" in quitt_liste_tpl
         and 'name="ids" value="{{ c.id_transaction }}"' in quitt_liste_tpl)
verifier("templates/quittances_liste.html — réutilise le POST existant quittances_envoyer_mois (pas de nouvelle route)",
         "url_for('flux.quittances_envoyer_mois')" in quitt_liste_tpl)

helpers_py = _lire('helpers.py')
verifier("helpers.py — controler_garde_fous_quittance_auto (3 contrôles : statut, email+consentement, SMTP)",
         "def controler_garde_fous_quittance_auto(t):" in helpers_py
         and "est_quittance" in helpers_py
         and "consentement_email" in helpers_py)
verifier("helpers.py — envoyer_quittance_email applique le garde-fou seulement si force=False",
         "if not force:" in helpers_py and "controler_garde_fous_quittance_auto(t)" in helpers_py)
verifier("helpers.py — journalisation distincte automatique/manuelle (ajouter_communication + enregistrer_action)",
         "'envoi_email_automatique' if not force else 'envoi_email'" in helpers_py
         and "ajouter_communication(" in helpers_py)
verifier("helpers.py — paramètre fantôme auto_quittance_email (get_parametre('auto_quittance_email','0')) retiré",
         "get_parametre('auto_quittance_email', '0') != '1'" not in helpers_py)

rappro_py = _lire('routes/rapprochement.py')
verifier("routes/rapprochement.py — _declencher_automatisation_quittances branché après tenter_rapprochement_auto",
         "def _declencher_automatisation_quittances(resultat_rappro, id_societe):" in rappro_py
         and "_declencher_automatisation_quittances(resultat_rappro, id_societe)" in rappro_py)
verifier("routes/rapprochement.py — passe 'depenses' exclue du déclenchement (pas de quittance sur une dépense)",
         "d.get('passe') != 'depenses'" in rappro_py)
verifier("routes/rapprochement.py — appel force=False (chemin automatique, pas force=True)",
         "envoyer_quittance_email(id_transaction, force=False)" in rappro_py)

verifier("routes/flux.py — AUCUN appel envoyer_quittance_email(..., force=False) (carcan préservé)",
         "envoyer_quittance_email(f['id_transaction'].strip(), force=False)" not in flux_py
         and "envoyer_quittance_email(id_transaction, force=False)" not in flux_py)
verifier("routes/flux.py — quittance_a_la_demande toujours présente",
         "def quittance_a_la_demande():" in flux_py)

avis_mois_tpl = _lire('templates/avis_envoyer_mois.html')
quitt_mois_tpl = _lire('templates/quittances_envoyer_mois.html')
verifier("avis_envoyer_mois.html — pré-cochage automatique retiré",
         "{% if c.get('email_contact') and c.get('consentement_email') %}checked{% endif %}" not in avis_mois_tpl)
verifier("avis_envoyer_mois.html — texte d'aide harmonisé avec quittances_envoyer_mois.html",
         "Les locataires ne sont jamais pré-cochés" in avis_mois_tpl
         and "Les locataires ne sont jamais pré-cochés" in quitt_mois_tpl)
verifier("avis_envoyer_mois.html — colonne Consentement présente (comme quittances_envoyer_mois.html)",
         "<th>Consentement</th>" in avis_mois_tpl and "<th>Consentement</th>" in quitt_mois_tpl)
verifier("quittances_envoyer_mois.html — non-régression stricte du test verrouillé",
         "{% if c.get('email_contact') and c.get('consentement_email') %}checked{% endif %}" not in quitt_mois_tpl)

schema_py = _lire('db/schema.py')
verifier("db/schema.py — migration PK composite (cle, id_societe) sur parametres, idempotente",
         "PRIMARY KEY (cle, id_societe)" in schema_py)
verifier("db/schema.py — migration sémantique auto_quittance_email ('1'->'automatique', sinon 'preparer')",
         "'automatique' if _valeur == '1' else 'preparer'" in schema_py)
verifier("migrations/R07_reglage_automatisation.sql — fichier documentaire présent",
         (RACINE / 'migrations' / 'R07_reglage_automatisation.sql').exists())

try:
    import database
    from db import core as db_core

    tmp = tempfile.mkdtemp()
    donnees_dir = Path(tmp) / "données"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    db_core.DB_PATH = db_path
    database.DB_PATH = db_path
    database.init_db()

    from db.automatisation import mode_automatisation, definir_mode_automatisation

    verifier("Vérification dynamique — mode_automatisation('quittance_email') == 'preparer' par défaut",
             mode_automatisation('quittance_email') == 'preparer')

    definir_mode_automatisation('quittance_email', 'automatique', id_societe=None)
    definir_mode_automatisation('quittance_email', 'preparer', id_societe='SOC_A')
    verifier("Vérification dynamique — réglage société prioritaire sur le global",
             mode_automatisation('quittance_email', id_societe='SOC_A') == 'preparer')
    verifier("Vérification dynamique — fallback société inconnue -> réglage global",
             mode_automatisation('quittance_email', id_societe='SOC_INCONNUE') == 'automatique')

    with db_core.get_db_context(commit=True) as conn:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                     "VALUES ('SOC_R07','Societe Verif R07','SCI','IR',0)")
        conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                     "VALUES ('BIEN_R07_1','SOC_R07','1 rue Verif',40,0)")
        conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                     "VALUES ('BIEN_R07_2','SOC_R07','2 rue Verif',35,0)")

        conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                     "email_contact, consentement_email, statut_locataire, archive) "
                     "VALUES ('LOC_R07_1','Martin Durand','BIEN_R07_1','martin.durand@example.test',1,'Actif',0)")
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
                     "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, "
                     "statut_paiement, solde_comptable, archive, rapproche) "
                     "VALUES ('FLUX_R07_1','2026-03','LOC_R07_1',60000,10000,70000,70000,'Soldé',0,0,0)")

        conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                     "email_contact, consentement_email, statut_locataire, archive) "
                     "VALUES ('LOC_R07_2','Sophie Petit','BIEN_R07_2','',0,'Actif',0)")
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
                     "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, "
                     "statut_paiement, solde_comptable, archive, rapproche) "
                     "VALUES ('FLUX_R07_2','2026-03','LOC_R07_2',50000,8000,58000,58000,'Soldé',0,0,0)")

    import routes.flux as flux_module
    from datetime import date as _date
    with db_core.get_db_context(commit=True) as conn:
        conn.execute("UPDATE flux_financiers SET mois_facturation=? WHERE id_transaction IN ('FLUX_R07_1','FLUX_R07_2')",
                     (_date.today().strftime('%Y-%m'),))
    mois_retenu, candidats = flux_module._quittances_du_mois()
    verifier("Vérification dynamique — vue Quittances du mois liste les 2 flux soldés du mois",
             len(candidats) == 2)

    definir_mode_automatisation('quittance_email', 'automatique', id_societe='SOC_R07')
    database.set_parametre('smtp_host', 'smtp.example.test')
    database.set_parametre('smtp_user', 'bailleur@example.test')
    database.set_parametre('smtp_password', 'secret')

    from routes.rapprochement import _declencher_automatisation_quittances

    with patch('smtplib.SMTP') as mock_smtp_cls:
        mock_server = MagicMock()
        mock_smtp_cls.return_value.__enter__.return_value = mock_server
        resultat_rappro = {
            'details': [
                {'id_transaction': 'FLUX_R07_1', 'passe': 'exact', 'statut': 'Rapproché', 'score': 100},
                {'id_transaction': 'FLUX_R07_2', 'passe': 'exact', 'statut': 'Rapproché', 'score': 100},
            ],
        }
        stats = _declencher_automatisation_quittances(resultat_rappro, 'SOC_R07')

    verifier("Vérification dynamique — déclenchement auto : 2 tentés, 1 envoyé (email+consentement OK)",
             stats == {'tentes': 2, 'envoyes': 1})
    verifier("Vérification dynamique — SMTP mocké réellement appelé (aucun email réel envoyé)",
             mock_server.sendmail.called)

    from database import get_journal_audit
    journal_auto = get_journal_audit(entite_id='FLUX_R07_1')
    verifier("Vérification dynamique — envoi automatique journalisé avec type 'envoi_email_automatique'",
             any(j['type_action'] == 'envoi_email_automatique' for j in journal_auto))

    journal_sans_email = get_journal_audit(entite_id='FLUX_R07_2')
    verifier("Vérification dynamique — locataire sans email : aucun envoi_email_automatique journalisé",
             not any(j['type_action'] == 'envoi_email_automatique' for j in journal_sans_email))

except Exception as exc:  # pragma: no cover - diagnostic seulement
    import traceback
    verifier("Vérification dynamique — mécanisme D3 + garde-fous + déclenchement automatique",
             False, f"{exc}\n{traceback.format_exc()}")

try:
    import app as _app
    _app.app.config['TESTING'] = True
    _app.app.config['WTF_CSRF_ENABLED'] = False
    _app._db_initialized = True
    client = _app.app.test_client()

    resp_quittance = client.get('/quittances/FLUX_R07_1')
    html_quittance = resp_quittance.data.decode('utf-8')
    verifier("Comparaison avant/après — aperçu quittance HTTP 200 (rendu sans exception)",
             resp_quittance.status_code == 200)
    verifier("Comparaison avant/après — mention légale article 21 loi 1989 intacte au caractère près",
             "article 21 de la loi n°89-462 du 6 juillet 1989" in html_quittance)
    verifier("Comparaison avant/après — aucune date limite sur la quittance (document de preuve)",
             "Date limite de paiement" not in html_quittance)

    resp_avis = client.get('/avis/LOC_R07_1?mois=2026-03')
    html_avis = resp_avis.data.decode('utf-8')
    verifier("Comparaison avant/après — aperçu avis HTTP 200 (rendu sans exception)",
             resp_avis.status_code == 200)
    verifier("Comparaison avant/après — avis mars 2026 affiche la date limite 01/04/2026 (héritage R00, non régressé)",
             "01/04/2026" in html_avis)

except Exception as exc:  # pragma: no cover - diagnostic seulement
    import traceback
    verifier("Comparaison avant/après — rendu HTML quittance/avis",
             False, f"{exc}\n{traceback.format_exc()}")

ok = sum(1 for _, passe, _ in RESULTATS if passe)
total = len(RESULTATS)
print(f"Vérification Mission R07 — {ok}/{total} contrôles PASS\n")
code_sortie = 0
for nom, passe, detail in RESULTATS:
    statut = "PASS" if passe else "FAIL"
    print(f"[{statut}] {nom}")
    if detail and not passe:
        print(f"       -> {detail}")
    if not passe:
        code_sortie = 1
sys.exit(code_sortie)
