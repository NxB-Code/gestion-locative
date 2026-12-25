"""Documentation retirée de la version publique."""
import re
import warnings
from pathlib import Path

RACINE_APP = Path(__file__).resolve().parent.parent
DOSSIERS_SCANNES = ('db', 'routes', 'services', 'templates', 'scripts')
MOTIF = re.compile(r'\b(?:total_appele|solde_comptable|report_mois_precedent)\b')
SUFFIXES_IGNORES = {'.pyc', '.png', '.jpg', '.jpeg', '.gif', '.ico', '.pdf', '.db', '.woff', '.woff2', '.ttf'}

LISTE_BLANCHE = {
    'db/constats_charges.py': 1,
    'db/core.py': 1,
    'db/documents.py': 2,
    'db/entites.py': 16,
    'db/faits_declares.py': 3,

    'db/fiscal/creances.py': 16,
    'db/fiscal/encaissements.py': 4,
    'db/fiscal/moteur_ir.py': 3,
    'db/loyers.py': 78,
    'db/operations.py': 7,
    'db/rapports_gestion.py': 7,
    'db/recherche.py': 1,
    'db/schema.py': 5,
    'db/ventilation_loyers.py': 6,
    'routes/dashboard.py': 2,
    'routes/fiscal.py': 6,
    'routes/flux.py': 11,
    'routes/locatif/avis.py': 2,
    'routes/locatif/rapports.py': 2,
    'services/cloture_mensuelle_directe.py': 10,
    'services/cockpit_pre_comptabilite.py': 3,
    'services/comptabilite_alertes.py': 1,
    'services/comptabilite_controle.py': 12,
    'services/couverture_reelle.py': 2,
    'services/export_excel_service.py': 1,
    'services/rapprochement_engine.py': 1,
    'templates/cloture_mensuelle_directe.html': 2,
    'templates/locataire_sortie.html': 1,
    'templates/locataire_sortie_bilan.html': 3,
    'templates/locataire_sortie_bilan_pdf.html': 2,
    'templates/locataires_form.html': 1,
    'templates/rapport_mensuel_pdf.html': 2,
    'templates/tresorerie.html': 7,
}

def compter_occurrences(racine=RACINE_APP):
    """Documentation retirée de la version publique."""
    fichiers = []
    for dossier in DOSSIERS_SCANNES:
        base = racine / dossier
        if base.is_dir():
            fichiers.extend(p for p in base.rglob('*') if p.is_file())
    fichiers.extend(p for p in racine.glob('*.py') if p.is_file())
    comptes = {}
    for chemin in sorted(fichiers):
        if '__pycache__' in chemin.parts or chemin.suffix.lower() in SUFFIXES_IGNORES:
            continue
        n = len(MOTIF.findall(chemin.read_bytes().decode('utf-8', errors='replace')))
        if n:
            comptes[chemin.relative_to(racine).as_posix()] = n
    return comptes

def ecarts_cliquet(comptes, liste_blanche):
    """Documentation retirée de la version publique."""
    nouveaux = sorted(f for f in comptes if f not in liste_blanche)
    hausses = {f: (liste_blanche[f], n) for f, n in comptes.items()
               if f in liste_blanche and n > liste_blanche[f]}
    baisses = {f: (a, comptes.get(f, 0)) for f, a in liste_blanche.items()
               if comptes.get(f, 0) < a}
    return nouveaux, hausses, baisses

def test_aucun_nouveau_lecteur_des_colonnes_chainees():
    """Documentation retirée de la version publique."""
    comptes = compter_occurrences()
    nouveaux, hausses, baisses = ecarts_cliquet(comptes, LISTE_BLANCHE)
    for fichier, (autorise, reel) in sorted(baisses.items()):
        warnings.warn(f"CLIQUET à resserrer : {fichier} passe de {autorise} à {reel} occurrence(s) ; "
                      f"mettre la liste blanche à {reel}.", UserWarning)
    assert not nouveaux, (
        "Nouveau lecteur des colonnes chaînées (total_appele, solde_comptable, report_mois_precedent) dans : "
        f"{nouveaux}. Lire l'appel propre et la ventilation par db/ventilation_loyers.py, ou justifier et "
        "ajouter le fichier à la liste blanche avec son rôle.")
    assert not hausses, (
        "Le nombre de lectures des colonnes chaînées AUGMENTE (fichier: (autorisé, réel)) : "
        f"{hausses}. Utiliser db/ventilation_loyers.py à la place.")

def test_cliquet_compte_par_fichier_pas_en_global():
    """Documentation retirée de la version publique."""
    liste = {'a.py': 10, 'b.py': 10}
    comptes = {'a.py': 11, 'b.py': 9}
    assert sum(comptes.values()) == sum(liste.values())
    nouveaux, hausses, baisses = ecarts_cliquet(comptes, liste)
    assert nouveaux == []
    assert hausses == {'a.py': (10, 11)}
    assert baisses == {'b.py': (10, 9)}

def test_cliquet_fichier_neuf_refuse_et_baisse_toleree():
    liste = {'a.py': 3}
    assert ecarts_cliquet({'a.py': 3, 'neuf.py': 1}, liste) == (['neuf.py'], {}, {})
    assert ecarts_cliquet({'a.py': 3}, liste) == ([], {}, {})
    assert ecarts_cliquet({'a.py': 2}, liste) == ([], {}, {'a.py': (3, 2)})
    assert ecarts_cliquet({}, liste) == ([], {}, {'a.py': (3, 0)})

def test_compter_occurrences_mot_entier_et_trois_noms(tmp_path):
    """Documentation retirée de la version publique."""
    (tmp_path / 'db').mkdir()
    (tmp_path / 'templates').mkdir()
    (tmp_path / 'db' / 'x.py').write_text(
        "a = f['total_appele'] + f['solde_comptable']\nb = total_appele_ajuste\n", encoding='utf-8')
    (tmp_path / 'templates' / 'y.html').write_text("{{ t.report_mois_precedent }}", encoding='utf-8')
    (tmp_path / 'racine.py').write_text("# solde_comptable\n", encoding='utf-8')
    assert compter_occurrences(tmp_path) == {'db/x.py': 2, 'racine.py': 1, 'templates/y.html': 1}
