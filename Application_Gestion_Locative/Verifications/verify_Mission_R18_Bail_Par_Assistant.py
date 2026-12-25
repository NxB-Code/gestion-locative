"""Documentation retirée de la version publique."""
import os
import sys
import shutil
import sqlite3
import tempfile
from datetime import date, timedelta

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
    tmp_dir = tempfile.mkdtemp(prefix='verify_r18_')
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
            ("SOC-R18", "SCI Verif R18", "SCI"),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                   type_lot, regime_location, surface_m2, loyer_hc_base,
                   charges_base, dpe_classe, zone_tendue, archive)
               VALUES (?, ?, ?, 'Appartement', 'Vide', 42.0, 85000, 5000,
                       'D', 0, 0)""",
            ("BIEN-R18", "SOC-R18", "12 rue Verif, 75020 Paris"),
        )

        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                   type_document, nom_fichier, date_emission, date_expiration,
                   statut)
               VALUES (?, 'bien', 'BIEN-R18', 'DPE', 'dpe.pdf',
                       '2024-01-01', '2099-01-01', 'Valide')""",
            ("DOC-DPE-R18",),
        )

        echeance_proche = (date.today() + timedelta(days=90)).isoformat()
        conn.execute(
            """INSERT INTO locataires (id_locataire, identite_complete,
                   id_bien_affecte, statut_locataire, date_entree_bail,
                   date_expiration_bail, loyer_hc_bail, charges_bail,
                   depot_garantie, renouvellement_tacite)
               VALUES (?, 'Alice Martin', 'BIEN-R18', 'Actif',
                       '2023-01-01', ?, 85000, 5000, 85000, 1)""",
            ("LOC-R18", echeance_proche),
        )

        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                   type_lot, regime_location, surface_m2, dpe_classe, archive)
               VALUES (?, ?, ?, 'Appartement', 'Vide', 40.0, 'D', 0)""",
            ("BIEN-ECH", "SOC-R18", "9 rue Echeance, 75020 Paris"),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, identite_complete,
                   id_bien_affecte, statut_locataire, date_entree_bail,
                   date_expiration_bail, loyer_hc_bail, charges_bail,
                   depot_garantie)
               VALUES (?, 'Claire Echeance', 'BIEN-ECH', 'Actif',
                       '2023-01-01', ?, 80000, 4000, 80000)""",
            ("LOC-ECH", echeance_proche),
        )

        conn.execute(
            """INSERT INTO baux (id_locataire, version, type_bail, statut,
                   date_debut, date_fin, regime_location, loyer_hc_bail,
                   charges_bail, genere_app)
               VALUES (?, 1, 'Nouveau', 'Signé', '2023-01-01', ?, 'Vide',
                       80000, 4000, 1)""",
            ("LOC-ECH", echeance_proche),
        )

        conn.execute(
            """INSERT INTO locataires (id_locataire, identite_complete,
                   statut_locataire) VALUES (?, 'Sans Bien', 'Actif')""",
            ("LOC-SANSBIEN",),
        )

        for suffixe, classe_g in (('', 'G'), ('-MIN', 'g'), ('-ESP', ' G ')):
            conn.execute(
                """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                       type_lot, regime_location, surface_m2, loyer_hc_base,
                       charges_base, dpe_classe, zone_tendue, archive)
                   VALUES (?, ?, ?, 'Appartement', 'Vide', 30.0, 60000, 3000,
                           ?, 0, 0)""",
                (f"BIEN-G{suffixe}", "SOC-R18",
                 f"3 rue Passoire{suffixe}, 75020 Paris", classe_g),
            )
            conn.execute(
                """INSERT INTO documents (id_document, type_entite, id_entite,
                       type_document, nom_fichier, date_emission,
                       date_expiration, statut)
                   VALUES (?, 'bien', ?, 'DPE', 'dpeg.pdf',
                           '2024-01-01', '2099-01-01', 'Valide')""",
                (f"DOC-DPE-G{suffixe}", f"BIEN-G{suffixe}"),
            )
            conn.execute(
                """INSERT INTO locataires (id_locataire, identite_complete,
                       id_bien_affecte, statut_locataire, date_entree_bail,
                       loyer_hc_bail) VALUES (?, ?, ?, 'Actif',
                       '2024-01-01', 60000)""",
                (f"LOC-G{suffixe}", f"Bob Passoire{suffixe}", f"BIEN-G{suffixe}"),
            )

        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                   type_lot, regime_location, surface_m2, dpe_classe, archive)
               VALUES (?, ?, ?, 'Appartement', 'Vide', 30.0, '', 0)""",
            ("BIEN-COPRO", "SOC-R18", "5 rue Copro, 75020 Paris"),
        )
        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                   type_document, nom_fichier, date_emission, date_expiration,
                   statut)
               VALUES (?, 'bien', 'BIEN-COPRO', 'dpe_copropriete', 'copro.pdf',
                       '2024-09-01', '2099-01-01', 'Valide')""",
            ("DOC-DPE-COPRO",),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, identite_complete,
                   id_bien_affecte, statut_locataire, date_entree_bail,
                   loyer_hc_bail) VALUES (?, 'Carl Copro', 'BIEN-COPRO', 'Actif',
                   '2024-01-01', 60000)""",
            ("LOC-COPRO",),
        )
        conn.commit()
        conn.close()

        client = flask_app_module.app.test_client()

        resp = client.get('/locataire/LOC-R18/baux')
        html = resp.data.decode('utf-8')
        check("A1 baux_liste : GET 200", resp.status_code == 200)
        check("A1 baux_liste : bouton unique « Créer un bail » present",
              '/bail/assistant' in html and 'Créer un bail' in html)
        check("A1 baux_liste : jargon « aucune trace en base » supprime",
              'aucune trace en base' not in html and 'éphémère' not in html.lower())

        resp = client.get('/locataire/LOC-R18/bail/assistant')
        html = resp.data.decode('utf-8')
        check("A2 assistant : GET 200", resp.status_code == 200)
        check("A2 assistant : jargon banni (trace en base / éphémère)",
              'trace en base' not in html and 'éphémère' not in html.lower())

        check("A3 assistant : pas de question de régime superflue (donnée fiable)",
              'à renseigner' not in html)

        resp = client.get('/locataire/LOC-R18/bail/assistant?etape=sortie')
        html = resp.data.decode('utf-8')
        check("A4 assistant sortie : aperçu éphémère présent",
              '/baux/apercu-ephemere' in html)
        check("A4 assistant sortie : téléchargement éphémère présent",
              '/baux/telecharger-ephemere' in html)
        check("A4 assistant sortie : enregistrer brouillon présent",
              '/baux/enregistrer-brouillon' in html)
        check("A4 assistant sortie : libellés en langage clair (pas de jargon)",
              'trace en base' not in html and 'éphémère' not in html.lower())

        resp = client.post('/locataire/LOC-R18/baux/telecharger-ephemere',
                            data={'date_debut': '2026-01-01'})
        check("A5 route téléchargement éphémère : DOCX servi (200 + mimetype)",
              resp.status_code == 200
              and 'wordprocessingml' in resp.headers.get('Content-Type', ''))

        resp = client.post('/locataire/LOC-R18/baux/enregistrer-brouillon',
                            data={'date_debut': '2026-01-01'}, follow_redirects=False)
        check("A5 route brouillon : redirection 302 (enregistrement)",
              resp.status_code == 302)

        resp = client.get('/locataire/LOC-R18/bail/echeance')
        html = resp.data.decode('utf-8')
        check("B1 échéance : GET 200", resp.status_code == 200)
        check("B1 échéance : les deux options expliquées avant le choix",
              "Courrier d'information" in html and 'Renouvellement structuré' in html)
        check("B2 échéance : recommandation (suggestion) affichée",
              'Suggestion' in html)
        check("B2 échéance : les deux options cliquables (renouvellement)",
              '/bail/renouveler' in html)

        resp = client.get('/locataire/LOC-ECH/acte-reconduction-tacite')
        html = resp.data.decode('utf-8')
        check("B3 bandeau reconduction : aperçu accessible (200)",
              resp.status_code == 200, detail=f"status={resp.status_code}")
        check("B3 bandeau reconduction : ne redirige plus vers « le formulaire "
              "de renouvellement » (choix déplacé en amont)",
              'utilisez plutôt' not in html)
        check("B3 bandeau reconduction : renvoie au choix d'échéance en amont",
              '/bail/echeance' in html)

        resp = client.get('/locataires/LOC-R18/modifier')
        html = resp.data.decode('utf-8')
        check("B4 fiche locataire : GET 200", resp.status_code == 200)
        check("B4 case reconduction tacite : texte d'aide « n'engage rien »",
              'ne génère aucun document' in html or 'ne déclenche aucune action' in html)
        check("B4 case reconduction tacite : renvoi vers « Échéance du bail »",
              '/bail/echeance' in html)

        resp = client.get('/locataire/LOC-SANSBIEN/bail/assistant?etape=controles')
        html = resp.data.decode('utf-8')

        check("C1 assistant contrôles : locataire sans bien -> message nommé",
              'pas de bien affecté' in html)
        check("C1 assistant contrôles : lien de correction « Associer un bien »",
              'Associer un bien' in html)

        resp = client.get('/locataire/LOC-G/bail/assistant?etape=controles')
        html = resp.data.decode('utf-8')
        check("C2 assistant contrôles : DPE classe G -> message réglementaire nommé",
              'DPE G' in html or 'classés DPE G' in html)
        check("C2 assistant contrôles : lien vers la fiche du bien",
              '/biens/BIEN-G/modifier' in html)

        resp = client.get('/bail/LOC-G/telecharger', follow_redirects=True)
        html = resp.data.decode('utf-8')
        check("C3 génération bail G : message réglementaire nommé flashé",
              'DPE G' in html or 'classés DPE G' in html)
        check("C3 génération bail G : lien de correction cliquable présent",
              'href="/biens/BIEN-G/modifier"' in html)
        check("C3 génération bail : plus de message générique « contacter "
              "l'administrateur »",
              "contacter l'administrateur" not in html)

        for suffixe, libelle in (('-MIN', 'minuscule'), ('-ESP', 'avec espaces')):
            r0 = client.get(f'/bail/LOC-G{suffixe}/telecharger',
                            follow_redirects=False)
            resp = client.get(f'/bail/LOC-G{suffixe}/telecharger',
                              follow_redirects=True)
            html = resp.data.decode('utf-8')
            check(f"C3bis classe G {libelle} : génération refusée (302, pas de DOCX)",
                  r0.status_code == 302
                  and 'wordprocessingml' not in r0.headers.get('Content-Type', ''))
            check(f"C3bis classe G {libelle} : message réglementaire nommé + lien",
                  'Interdiction de location' in html
                  and f'href="/biens/BIEN-G{suffixe}/modifier"' in html)

        r0 = client.get('/bail/LOC-COPRO/telecharger', follow_redirects=False)
        resp = client.get('/bail/LOC-COPRO/telecharger', follow_redirects=True)
        html = resp.data.decode('utf-8')
        check("C8 seul DPE copropriété : génération refusée (302, pas de DOCX)",
              r0.status_code == 302
              and 'wordprocessingml' not in r0.headers.get('Content-Type', ''))
        check("C8 seul DPE copropriété : flash « DPE manquant » + lien fiche bien",
              'DPE manquant' in html
              and 'href="/biens/BIEN-COPRO/modifier"' in html)

        resp = client.get('/locataire/LOC-R18/bail/renouveler')
        html = resp.data.decode('utf-8')
        check("C4 renouvellement : GET 200", resp.status_code == 200)
        check("C4 renouvellement : badge de provenance du loyer present",
              'badgeProvenanceLoyer' in html
              and ('Calcul / indexation' in html or 'Saisie manuelle' in html))

        resp = client.get('/locataire/LOC-R18/baux/importer')
        html = resp.data.decode('utf-8')
        check("C5 import bail : GET 200", resp.status_code == 200)
        check("C5 import bail : badge « Reprise non prouvée » sur les données",
              'Reprise non prouvée' in html)

        with open(os.path.join(APP_DIR, 'routes', 'baux.py'), encoding='utf-8') as fh:
            code_baux = '\n'.join(l.split('#', 1)[0] for l in fh)
        check("C6 routes/baux.py : aucun flash générique « contacter "
              "l'administrateur » restant",
              "Veuillez réessayer ou contacter l'administrateur" not in code_baux)

        with open(os.path.join(APP_DIR, 'routes', 'locataires.py'), encoding='utf-8') as fh:
            code_loc = fh.read()
        check("C7 routes/locataires.py : upload document -> message métier stable",
              "Erreur enregistrement document {original_name} : {e}" not in code_loc
              and "n'a pas pu être enregistré" in code_loc)
        check("C7 routes/locataires.py : régularisation sortie -> flash visible ajouté",
              "n'a pas pu être calculée" in code_loc)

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
