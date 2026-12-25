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
    tmp_dir = tempfile.mkdtemp(prefix='verify_r17_')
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
            "INSERT INTO societes (id_societe, nom_societe, regime_fiscal) VALUES (?, ?, ?)",
            ("SOC-VERIF", "SCI Verif R17", "IR"),
        )
        conn.commit()
        conn.close()

        client = flask_app_module.app.test_client()

        resp = client.get('/biens/ajouter')
        html = resp.data.decode('utf-8')
        check("GET /biens/ajouter renvoie 200", resp.status_code == 200)
        volets_avances = [
            'accordion-caracteristiques', 'section-encadrement', 'accordion-financier',
            'bloc-gli', 'bloc-gestion-deleguee', 'accordion-tva',
        ]
        absents = [v for v in volets_avances if f'id="{v}"' not in html]
        check(
            "Écran de création : aucun volet avancé visible (GLI/TVA/gestion déléguée/"
            "encadrement/caractéristiques/financier)",
            len(absents) == len(volets_avances),
            detail=f"volets encore présents : {set(volets_avances) - set(absents)}",
        )
        champs_essentiels = [
            'id_bien', 'select_societe', 'type_lot', 'adresse_numero_rue',
            'adresse_code_postal', 'adresse_ville', 'loyer_hc_base', 'charges_base',
            'statut_bien',
        ]
        manquants = [c for c in champs_essentiels if f'id="{c}"' not in html and f'name="{c}"' not in html]
        check("Écran de création : tous les champs essentiels sont présents",
              len(manquants) == 0, detail=f"manquants : {manquants}")

        resp = client.post('/biens/ajouter', data={
            'id_bien': 'VERIF-BIEN-1', 'id_societe': 'SOC-VERIF',
            'adresse_numero_rue': '1 rue Verif', 'adresse_code_postal': '75020',
            'adresse_ville': 'Paris', 'type_lot': 'Appartement',
            'regime_location': 'Vide',
        }, follow_redirects=False)
        check("Après création : redirection HTTP 302", resp.status_code == 302)
        location = resp.headers.get('Location', '')
        check("Redirection pointe vers biens_modifier (écran Compléter la fiche)",
              '/biens/VERIF-BIEN-1/modifier' in location, detail=location)

        resp2 = client.get(location)
        html2 = resp2.data.decode('utf-8')
        check("Flash de confirmation de création présent", 'ajouté' in html2)
        volets_presents = [v for v in volets_avances if f'id="{v}"' in html2]
        check("Écran Compléter la fiche : les volets avancés redeviennent visibles",
              len(volets_presents) == len(volets_avances))
        for volet_collapse in ['collapse-caracteristiques', 'collapse-financier', 'collapse-gli']:
            check(f"Volet {volet_collapse} fermé par défaut (classe 'collapse' sans 'show')",
                  f'id="{volet_collapse}" class="collapse"' in html2 or
                  f'id="{volet_collapse}" class="collapse "' in html2)

        resp = client.post('/biens/ajouter', data={
            'id_bien': 'VERIF-CP-KO', 'id_societe': 'SOC-VERIF',
            'adresse_numero_rue': '2 rue Verif', 'adresse_code_postal': '7501',
            'adresse_ville': 'Paris', 'type_lot': 'Appartement',
            'regime_location': 'Vide',
        }, follow_redirects=True)
        html = resp.data.decode('utf-8')
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT zone_tendue FROM biens WHERE id_bien = ?", ('VERIF-CP-KO',)
        ).fetchone()
        conn.close()
        check("CP mal formé : le bien est quand même créé", row is not None)
        check("CP mal formé : zone_tendue reste à 0", row is not None and row[0] == 0)
        check("CP mal formé : avertissement explicite visible (5 chiffres attendus)",
              "n'est pas valide" in html or "n&#39;est pas valide" in html)
        check("CP mal formé : mention du risque dépôt de garantie",
              'dépôt de garantie' in html or 'depot de garantie' in html)

        resp = client.post('/biens/ajouter', data={
            'id_bien': 'VERIF-CP-ZT', 'id_societe': 'SOC-VERIF',
            'adresse_numero_rue': '3 rue Verif', 'adresse_code_postal': '75020',
            'adresse_ville': 'Paris', 'type_lot': 'Appartement',
            'regime_location': 'Vide',
        }, follow_redirects=True)
        html = resp.data.decode('utf-8')
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT zone_tendue FROM biens WHERE id_bien = ?", ('VERIF-CP-ZT',)
        ).fetchone()
        conn.close()
        check("CP valide en zone tendue : zone_tendue=1", row is not None and row[0] == 1)
        check("CP valide en zone tendue : flash info de détection présent",
              'Zone tendue détectée automatiquement' in html)

        resp = client.post('/biens/ajouter', data={
            'id_bien': 'VERIF-CP-RURAL', 'id_societe': 'SOC-VERIF',
            'adresse_numero_rue': '4 rue Verif', 'adresse_code_postal': '12345',
            'adresse_ville': 'Villagelointain', 'type_lot': 'Appartement',
            'regime_location': 'Vide',
        }, follow_redirects=True)
        html = resp.data.decode('utf-8')
        check("CP rural valide : aucun avertissement de format",
              "n'est pas valide" not in html)
        check("CP rural valide : aucune détection zone tendue superflue",
              'Zone tendue détectée automatiquement' not in html)

        resp = client.post('/biens/ajouter', data={
            'id_bien': 'VERIF-LRM', 'id_societe': 'SOC-VERIF',
            'adresse_numero_rue': '5 rue Verif', 'adresse_code_postal': '75020',
            'adresse_ville': 'Paris', 'type_lot': 'Appartement',
            'regime_location': 'Vide',
        }, follow_redirects=True)
        loc_lrm = '/biens/VERIF-LRM/modifier'
        resp = client.post(loc_lrm, data={
            'id_societe': 'SOC-VERIF', 'adresse_numero_rue': '5 rue Verif',
            'adresse_code_postal': '75020', 'adresse_ville': 'Paris',
            'type_lot': 'Appartement', 'regime_location': 'Vide',
            'statut_bien': 'Loué', 'indice_revision': 'IRL',
            'loyer_reference': '700.00', 'loyer_reference_majore': '',
        }, follow_redirects=True)
        html = resp.data.decode('utf-8')
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT loyer_reference_majore FROM biens WHERE id_bien = ?", ('VERIF-LRM',)
        ).fetchone()
        conn.close()
        check("loyer_reference_majore calculé = 84000 centimes (700 x 1.20)",
              row is not None and row[0] == 84000, detail=str(row))
        check("Flash de confirmation du calcul automatique présent",
              'calculé automatiquement à 840,00' in html)

        resp = client.post('/biens/ajouter', data={
            'id_bien': 'VERIF-LRM-MANUEL', 'id_societe': 'SOC-VERIF',
            'adresse_numero_rue': '6 rue Verif', 'adresse_code_postal': '75020',
            'adresse_ville': 'Paris', 'type_lot': 'Appartement',
            'regime_location': 'Vide',
        }, follow_redirects=True)
        resp = client.post('/biens/VERIF-LRM-MANUEL/modifier', data={
            'id_societe': 'SOC-VERIF', 'adresse_numero_rue': '6 rue Verif',
            'adresse_code_postal': '75020', 'adresse_ville': 'Paris',
            'type_lot': 'Appartement', 'regime_location': 'Vide',
            'statut_bien': 'Loué', 'indice_revision': 'IRL',
            'loyer_reference': '700.00', 'loyer_reference_majore': '900.00',
        }, follow_redirects=True)
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT loyer_reference_majore FROM biens WHERE id_bien = ?",
            ('VERIF-LRM-MANUEL',)
        ).fetchone()
        conn.close()
        check("Valeur saisie manuellement (900€) jamais écrasée par le calcul auto",
              row is not None and row[0] == 90000, detail=str(row))

        resp = client.get('/biens/ajouter')
        check("Écran d'ajout : aucune mention 'DEC-055'",
              'DEC-055' not in resp.data.decode('utf-8'))
        resp = client.get('/biens')
        check("Écran liste des biens : aucune mention 'DEC-055'",
              'DEC-055' not in resp.data.decode('utf-8'))

        conn = sqlite3.connect(db_path)
        conn.execute(
            "UPDATE biens SET reserve_pilotage = 'cycle_locatif_non_prouve' WHERE id_bien = ?",
            ('VERIF-BIEN-1',)
        )
        conn.commit()
        row = conn.execute(
            "SELECT reserve_pilotage FROM biens WHERE id_bien = ?", ('VERIF-BIEN-1',)
        ).fetchone()
        conn.close()
        check("Valeur stockée 'cycle_locatif_non_prouve' toujours utilisable en base",
              row is not None and row[0] == 'cycle_locatif_non_prouve')
        resp = client.get('/biens/VERIF-BIEN-1/modifier')
        check("name='reserve_pilotage' toujours présent dans le formulaire",
              'name="reserve_pilotage"' in resp.data.decode('utf-8'))

        resp = client.post('/societes/ajouter', data={
            'id_societe': 'SOC-CLOTURE-KO', 'nom_societe': 'SCI Cloture KO',
            'date_cloture_exercice': 'abcd',
        }, follow_redirects=True)
        html = resp.data.decode('utf-8')
        check("Clôture format invalide : message d'erreur bloquant explicite",
              "n'est pas valide" in html or "n&#39;est pas valide" in html)
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT * FROM societes WHERE id_societe = ?", ('SOC-CLOTURE-KO',)
        ).fetchone()
        conn.close()
        check("Clôture format invalide : rien n'est enregistré", row is None)

        resp = client.post('/societes/ajouter', data={
            'id_societe': 'SOC-CLOTURE-OK', 'nom_societe': 'SCI Cloture OK',
            'date_cloture_exercice': '31/12',
        }, follow_redirects=True)
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT date_cloture_exercice FROM societes WHERE id_societe = ?",
            ('SOC-CLOTURE-OK',)
        ).fetchone()
        conn.close()
        check("Clôture format valide JJ/MM acceptée et enregistrée",
              row is not None and row[0] == '31/12')

        resp = client.post('/societes/ajouter', data={
            'id_societe': 'SOC-CLOTURE-VIDE', 'nom_societe': 'SCI Cloture Vide',
            'date_cloture_exercice': '',
        }, follow_redirects=True)
        check("Clôture vide toujours autorisée (HTTP 200)", resp.status_code == 200)

        conn = sqlite3.connect(db_path)
        conn.execute(
            """INSERT INTO biens (
                id_bien, id_societe, adresse_complete, adresse_numero_rue,
                adresse_code_postal, adresse_ville, type_lot, regime_location,
                surface_m2, loyer_hc_base, charges_base, archive, zone_tendue,
                gli_active, gli_assureur, gli_numero_contrat
            ) VALUES (?, ?, ?, ?, ?, ?, 'Appartement', 'Meublé', 20.0, 70000, 5000, 0, 0,
                      1, 'Assureur Verif', 'CONTRAT-VERIF')""",
            ('VERIF-COMPLET', 'SOC-VERIF', '7 rue Verif, 75020 Paris', '7 rue Verif',
             '75020', 'Paris'),
        )
        conn.commit()
        conn.close()
        resp = client.post('/biens/VERIF-COMPLET/modifier', data={
            'id_societe': 'SOC-VERIF', 'adresse_numero_rue': '7 rue Verif',
            'adresse_code_postal': '75020', 'adresse_ville': 'Paris',
            'type_lot': 'Appartement', 'regime_location': 'Meublé',
            'statut_bien': 'Loué', 'indice_revision': 'IRL', 'surface_m2': '20.0',
            'loyer_hc_base': '700.00', 'charges_base': '50.00',
            'gli_active': '1', 'gli_assureur': 'Assureur Verif',
            'gli_numero_contrat': 'CONTRAT-VERIF',
        }, follow_redirects=True)
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT gli_active, gli_assureur, gli_numero_contrat FROM biens WHERE id_bien = ?",
            ('VERIF-COMPLET',)
        ).fetchone()
        conn.close()
        check("Modification bien existant : GLI conservé (pas de perte de données)",
              row == (1, 'Assureur Verif', 'CONTRAT-VERIF'), detail=str(row))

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
