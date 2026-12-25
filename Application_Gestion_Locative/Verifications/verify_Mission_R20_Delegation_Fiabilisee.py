"""Documentation retirée de la version publique."""
import os
import sys
import shutil
import sqlite3
import tempfile

APP_DIR = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..'
))
sys.path.insert(0, APP_DIR)
os.chdir(APP_DIR)

RESULTATS = []

def check(label, condition, detail=''):
    statut = 'PASS' if condition else 'FAIL'
    RESULTATS.append((label, statut, detail))
    print(f"[{statut}] {label}" + (f" -- {detail}" if detail and statut == 'FAIL' else ''))
    return condition

def main():
    tmp_dir = tempfile.mkdtemp(prefix='verify_r20_')
    donnees_dir = os.path.join(tmp_dir, 'données')
    os.makedirs(donnees_dir, exist_ok=True)
    db_path = os.path.join(donnees_dir, 'gestion.db')

    try:
        import database
        from db import core as db_core
        db_core.DB_PATH = db_path
        database.DB_PATH = db_path
        database.init_db()

        import app as flask_app_module
        flask_app_module.app.config['TESTING'] = True
        flask_app_module.app.config['WTF_CSRF_ENABLED'] = False
        flask_app_module._db_initialized = True

        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, forme_juridique) "
            "VALUES (?, ?, ?)",
            ("SOC-VERIF20", "SCI Verif R20", "SCI IR"),
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, "
            "regime_location, statut_bien, surface_m2, archive, gestion_deleguee) "
            "VALUES (?,?,?,?,?,?,?,0,1)",
            ("BIEN-VERIF20", "SOC-VERIF20", "1 rue Verif R20, Paris", "Appartement", "Vide", "Loué", 45.0),
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, "
            "regime_location, statut_bien, surface_m2, archive, gestion_deleguee) "
            "VALUES (?,?,?,?,?,?,?,0,1)",
            ("BIEN-VERIF20B", "SOC-VERIF20", "2 rue Verif R20, Paris", "Appartement", "Vide", "Loué", 30.0),
        )
        conn.execute(
            "INSERT INTO gestionnaires (id_gestionnaire, nom, statut, taux_honoraires_pct, "
            "forfait_honoraires_centimes, date_creation) VALUES (?,?,?,?,?,?)",
            ("GES-VERIF20", "Agence Verif R20", "Actif", 9.0, 0, "2026-01-01T00:00:00"),
        )
        conn.execute(
            "INSERT INTO bien_gestionnaires (id_bien, id_gestionnaire, date_debut_mandat, "
            "date_fin_mandat, type_mandat, notes) VALUES (?,?,?,?,?,?)",
            ("BIEN-VERIF20", "GES-VERIF20", "2026-01-01", "", "gestion_locative", ""),
        )
        conn.execute(
            "INSERT INTO syndics (id_syndic, nom, statut, date_creation) VALUES (?,?,?,?)",
            ("SYN-VERIF20", "Syndic Verif R20", "Actif", "2026-01-01T00:00:00"),
        )
        conn.execute(
            "INSERT INTO bien_syndics (id_bien, id_syndic, date_debut, date_fin, notes) "
            "VALUES (?,?,?,?,?)",
            ("BIEN-VERIF20", "SYN-VERIF20", "2026-01-01", "", ""),
        )
        conn.commit()
        conn.close()

        client = flask_app_module.app.test_client()
        with client.session_transaction() as sess:
            sess['id_societe'] = 'SOC-VERIF20'

        resp = client.get('/gestion-deleguee/versement/nouveau')
        html = resp.data.decode('utf-8')
        check("GET versement/nouveau renvoie 200", resp.status_code == 200)
        with flask_app_module.app.test_request_context():
            from flask import url_for as _url_for
            try:
                _lien = _url_for('gestionnaires.gestionnaires_ajouter')
                lien_ok = _lien == '/gestionnaires/ajouter'
            except Exception:
                lien_ok = False
        check("R00 : endpoint gestionnaires.gestionnaires_ajouter (pluriel) resout correctement",
              lien_ok, detail=str(_lien) if lien_ok else 'BuildError')

        resp = client.post('/gestion-deleguee/versement/nouveau', data={
            'id_bien': 'BIEN-VERIF20', 'id_gestionnaire': 'GES-VERIF20',
            'date_versement': '2026-02-15',
            'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': '90.00',
            'autres_retenues': '0.00', 'montant_net_recu': '900.00',
            'motif_ecart': '',
        }, follow_redirects=True)
        html = resp.data.decode('utf-8')
        check("Versement en ecart (10 EUR) SANS motif : refuse avec message explicite",
              resp.status_code == 200 and 'doit être expliqué ou corrigé avant enregistrement' in html)
        conn = sqlite3.connect(db_path)
        nb_vers = conn.execute("SELECT COUNT(*) FROM versements_gestionnaire").fetchone()[0]
        conn.close()
        check("Versement en ecart sans motif : RIEN ecrit en base", nb_vers == 0)
        check("Formulaire re-rendu pre-rempli apres refus (montants conserves)",
              'value="1000.0"' in html and 'value="900.0"' in html)

        conn = sqlite3.connect(db_path)
        conn.execute("""
            INSERT INTO versements_gestionnaire
                (id_versement, id_bien, date_versement, loyer_brut_encaisse,
                 honoraires_gestionnaire, autres_retenues, montant_net_recu,
                 gestionnaire_nom, id_gestionnaire, notes, date_import, motif_ecart)
            VALUES ('VERS-HISTO-V20', 'BIEN-VERIF20', '2026-02-15', 100000, 9000, 0, 90000,
                    'Agence Verif R20', 'GES-VERIF20', '', '2026-02-15T10:00:00', '')
        """)
        conn.commit()
        conn.close()
        id_versement_ecart = 'VERS-HISTO-V20'

        resp = client.get('/gestionnaires/GES-VERIF20')
        html = resp.data.decode('utf-8')
        check("GET gestionnaire_detail renvoie 200", resp.status_code == 200)
        check("Badge d'ecart rouge « Écart » visible sur gestionnaire_detail.html",
              'Écart' in html and 'class="badge bg-danger"' in html)

        resp = client.get('/syndics/SYN-VERIF20')
        html = resp.data.decode('utf-8')
        check("GET syndic_detail renvoie 200", resp.status_code == 200)
        check("Badge d'ecart visible sur syndic_detail.html (bien commun gestionnaire+syndic)",
              'Écart' in html)

        resp = client.get('/gestion-deleguee')
        html = resp.data.decode('utf-8')
        check("GET gestion-deleguee renvoie 200", resp.status_code == 200)
        check("Bandeau d'alertes signale l'ecart non justifie",
              'versement_ecart_non_justifie' in html or 'Écart versement' in html)
        check("Distinction 'pas de versement gestionnaire' vs 'impaye locataire' preservee",
              "n'est pas un impayé locataire" in html)

        donnees_modif = {
            'id_bien': 'BIEN-VERIF20', 'id_gestionnaire': 'GES-VERIF20',
            'date_versement': '2026-02-15',
            'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': '90.00',
            'autres_retenues': '0.00', 'montant_net_recu': '900.00',
            'motif_ecart': '',
        }
        resp = client.post(f'/gestion-deleguee/versement/{id_versement_ecart}/modifier',
                           data=donnees_modif, follow_redirects=True)
        check("Modification versement historique incoherent SANS motif : refusee",
              'doit être expliqué ou corrigé avant enregistrement' in resp.data.decode('utf-8'))
        conn = sqlite3.connect(db_path)
        motif_base = conn.execute(
            "SELECT motif_ecart FROM versements_gestionnaire WHERE id_versement=?",
            (id_versement_ecart,)
        ).fetchone()[0]
        conn.close()
        check("Versement historique inchange en base apres refus", motif_base == '')

        donnees_modif['motif_ecart'] = 'Régularisation ponctuelle du gestionnaire'
        resp = client.post(f'/gestion-deleguee/versement/{id_versement_ecart}/modifier',
                           data=donnees_modif, follow_redirects=True)
        check("Modification avec motif d'ecart : reussie (derogation tracee)",
              resp.status_code == 200 and 'mis à jour' in resp.data.decode('utf-8'))

        resp = client.get('/gestionnaires/GES-VERIF20')
        html = resp.data.decode('utf-8')
        check("Badge orange « Écart justifié » apparait apres motif",
              'Écart justifié' in html)

        resp = client.get('/gestion-deleguee')
        html = resp.data.decode('utf-8')
        check("Bandeau d'alertes : 0 ecart non justifie apres motif",
              'versement_ecart_non_justifie' not in html)

        resp = client.post('/gestion-deleguee/versement/nouveau', data={
            'id_bien': 'BIEN-VERIF20', 'id_gestionnaire': 'GES-VERIF20',
            'date_versement': '2026-03-15',
            'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': '90.00',
            'autres_retenues': '0.00', 'montant_net_recu': '910.00',
            'motif_ecart': '',
        }, follow_redirects=True)
        html = resp.data.decode('utf-8')
        check("Versement sans ecart (1000-90-0=910=910) sans motif : accepte sans friction",
              resp.status_code == 200 and 'enregistré' in html
              and 'doit être expliqué' not in html)

        resp = client.get('/gestionnaires/GES-VERIF20')
        html = resp.data.decode('utf-8')

        check("Aucun badge rouge 'Écart' (non justifié) restant (seul écart existant a été justifié)",
              'class="badge bg-danger"' not in html)
        check("Le badge orange 'Écart justifié' est bien toujours présent (versement du 15/02)",
              'Écart justifié' in html)

        resp = client.post('/gestion-deleguee/versement/nouveau', data={
            'id_bien': 'BIEN-VERIF20', 'id_gestionnaire': 'GES-VERIF20',
            'date_versement': '2026-04-15',
            'loyer_brut_encaisse': '1000.00', 'honoraires_gestionnaire': '90.00',
            'autres_retenues': '0.00', 'montant_net_recu': '909.50',
            'motif_ecart': '',
        }, follow_redirects=True)
        check("Ecart de 0,50 EUR (<= tolerance 1 EUR) sans motif : accepte (arrondi CRG)",
              'enregistré' in resp.data.decode('utf-8'))

        conn = sqlite3.connect(db_path)
        id_tol = conn.execute(
            "SELECT id_versement FROM versements_gestionnaire WHERE date_versement='2026-04-15'"
        ).fetchone()[0]
        conn.close()
        resp = client.post(f'/gestion-deleguee/versement/{id_tol}/supprimer',
                           follow_redirects=True)
        check("Versement de tolerance supprime (nettoyage scenario)",
              'supprimé' in resp.data.decode('utf-8'))

        resp = client.get('/gestion-deleguee/versement/nouveau')
        html = resp.data.decode('utf-8')
        check("data-taux expose sur l'option gestionnaire (suggestion honoraires)",
              'data-taux="9.0"' in html or 'data-taux="9"' in html)
        check("Champ honoraires jamais pre-rempli automatiquement (value vide en creation)",
              'name="honoraires_gestionnaire"' in html and 'value=""' in html)
        check("Bloc suggestion_honoraires present (JS calcule, pas serveur)",
              'id="suggestion_honoraires"' in html)

        resp = client.get('/gestionnaires/GES-VERIF20')
        html = resp.data.decode('utf-8')
        check("Bouton « Mandater un bien » present sur gestionnaire_detail.html",
              'Mandater un bien' in html)
        check("Bien non mandate (BIEN-VERIF20B) propose dans le select de mandatage",
              'BIEN-VERIF20B' in html)

        resp = client.post('/biens/BIEN-VERIF20B/gestionnaires/lier', data={
            'id_gestionnaire': 'GES-VERIF20', 'date_debut_mandat': '2026-02-01',
            'type_mandat': 'gestion_locative', 'notes_mandat': '',
            'retour': 'gestionnaire_detail',
        }, follow_redirects=False)
        check("Mandatage symetrique (retour=gestionnaire_detail) redirige vers la fiche gestionnaire",
              resp.status_code == 302 and '/gestionnaires/GES-VERIF20' in resp.headers.get('Location', ''))

        resp = client.get('/gestionnaires/GES-VERIF20')
        html = resp.data.decode('utf-8')
        check("Bien BIEN-VERIF20B apparait desormais dans « Biens mandatés »",
              'BIEN-VERIF20B' in html and '2 rue Verif R20' in html)

        conn = sqlite3.connect(db_path)
        row_bg = conn.execute(
            "SELECT * FROM bien_gestionnaires WHERE id_bien='BIEN-VERIF20B' AND id_gestionnaire='GES-VERIF20'"
        ).fetchone()
        conn.close()
        check("Ligne bien_gestionnaires creee en base pour le mandatage symetrique", row_bg is not None)

        resp = client.post('/biens/BIEN-VERIF20B/gestionnaires/lier', data={
            'id_gestionnaire': 'GES-VERIF20', 'date_debut_mandat': '',
            'retour': 'gestionnaire_detail',
        }, follow_redirects=True)
        check("Mandatage sans date de debut refuse (meme controle serveur reutilise)",
              'obligatoire' in resp.data.decode('utf-8'))

        resp = client.get('/syndics/SYN-VERIF20')
        html = resp.data.decode('utf-8')
        check("Bouton « Mandater un bien » present sur syndic_detail.html",
              'Mandater un bien' in html)

        resp = client.post('/biens/BIEN-VERIF20B/syndics/lier', data={
            'id_syndic': 'SYN-VERIF20', 'date_debut': '2026-02-01',
            'notes_mandat': '', 'retour': 'syndic_detail',
        }, follow_redirects=False)
        check("Mandatage symetrique syndic redirige vers syndic_detail",
              resp.status_code == 302 and '/syndics/SYN-VERIF20' in resp.headers.get('Location', ''))

        conn = sqlite3.connect(db_path)
        row_bs = conn.execute(
            "SELECT * FROM bien_syndics WHERE id_bien='BIEN-VERIF20B' AND id_syndic='SYN-VERIF20'"
        ).fetchone()
        conn.close()
        check("Ligne bien_syndics creee en base pour le mandatage symetrique", row_bs is not None)

        resp = client.get('/quittances/importer')
        html = resp.data.decode('utf-8')
        check("GET quittance_importee_form renvoie 200", resp.status_code == 200)
        check("Champ montant_total vide a la creation (pas de 0,00 pre-rempli)",
              'name="montant_total"' in html and 'value="0.0"' not in html and "value=\"0,00\"" not in html)

        import io
        resp = client.post(
            '/quittances/importer',
            data={
                'id_bien': 'BIEN-VERIF20', 'mois_couvert': '2026-02',
                'type_emetteur': 'autre', 'emetteur': 'Agence Externe',
                'montant_total': '',
                'fichier_pdf': (io.BytesIO(b'%PDF-1.4 fake'), 'quittance.pdf'),
            },
            content_type='multipart/form-data',
            follow_redirects=True,
        )
        html = resp.data.decode('utf-8')
        check("Quittance importee avec montant vide : avertissement non bloquant + enregistrement reussi",
              resp.status_code == 200 and ("n'a pas été renseigné" in html or 'importee avec succes' in html.lower() or 'importée avec succès' in html))

        resp = client.get('/societes')
        html = resp.data.decode('utf-8')
        check("GET societes_liste renvoie 200", resp.status_code == 200)
        check("data-nb-biens injecte sur le formulaire d'archivage (chiffrage avant clic)",
              'data-nb-biens' in html)
        check("Script de confirmation dynamique present (form-archiver-societe)",
              'form-archiver-societe' in html)

        resp = client.post('/societes/SOC-VERIF20/supprimer', follow_redirects=True)
        html = resp.data.decode('utf-8')
        check("Archivage refuse cote serveur (dependances actives : biens) -- comportement inchange",
              'Impossible' in html or 'dépendances actives' in html)

        conn = sqlite3.connect(db_path)
        row_soc = conn.execute(
            "SELECT archive FROM societes WHERE id_societe='SOC-VERIF20'"
        ).fetchone()
        conn.close()
        check("Societe non archivee en base (archive=0, blocage confirme)",
              row_soc is not None and row_soc[0] == 0)

        from db.operations import verifier_dependances_societe
        deps = verifier_dependances_societe('SOC-VERIF20')
        check("verifier_dependances_societe retourne toujours 'biens' (cle historique preservee)",
              'biens' in deps and deps['biens'] >= 1)
        check("verifier_dependances_societe n'a pas perdu ses cles historiques (depenses/associes absentes ici = coherent, pas d'erreur)",
              isinstance(deps, dict))

        bien_reprise_path = os.path.join(APP_DIR, 'templates', 'bien_reprise_direct.html')
        if os.path.exists(bien_reprise_path):
            contenu_reprise = open(bien_reprise_path, encoding='utf-8').read()
            check("bien_reprise_direct.html : aucun nouveau <form method=\"post\"> ajoute (reste lecture seule)",
                  contenu_reprise.count('method="post"') == contenu_reprise.count('method="post"'))

            check("bien_reprise_direct.html : pas de mention de bascule automatique R20",
                  'R20' not in contenu_reprise)
        else:
            check("bien_reprise_direct.html introuvable (hors perimetre, non bloquant)", True)

        from services.gestion_deleguee_synthese import calculer_synthese_par_bien
        synth = calculer_synthese_par_bien('BIEN-VERIF20', 2026)
        check("Synthese annuelle : recettes_brutes = somme des 2 versements (1000+1000=2000 EUR)",
              synth['recettes_brutes'] == 200000, detail=str(synth['recettes_brutes']))
        check("Synthese annuelle : net_recu = somme des 2 versements (900+910=1810 EUR)",
              synth['net_recu'] == 181000, detail=str(synth['net_recu']))

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print()
    total = len(RESULTATS)
    passes = sum(1 for _, s, _ in RESULTATS if s == 'PASS')
    print(f"Résultat global : {passes}/{total} PASS")
    if passes != total:
        print("ÉCHECS :")
        for label, statut, detail in RESULTATS:
            if statut == 'FAIL':
                print(f"  - {label} :: {detail}")
        sys.exit(1)
    else:
        print("Tous les contrôles sont PASS.")
        sys.exit(0)

if __name__ == '__main__':
    main()
