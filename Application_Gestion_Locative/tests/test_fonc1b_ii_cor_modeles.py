"""Documentation retirée de la version publique."""
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent

def _phrase(sujet, corps, connues):
    from db.documents import analyser_modele_email, decrire_problemes_modele
    return decrire_problemes_modele(analyser_modele_email(sujet, corps, connues))

def test_phrase_variable_inconnue_du_corps_nomme_la_ligne_et_la_variable():
    assert _phrase('Rappel', 'Bonjour\nP.H.\n{{ montant_inconnu }}', set()) == \
        'ligne 3 du corps, variable « montant_inconnu » inconnue'

def test_phrase_variable_inconnue_du_sujet_nomme_la_ligne_du_sujet():
    assert _phrase('Rappel\n{{ sujet_inconnu }}', 'Bonjour', set()) == \
        'ligne 2 du sujet, variable « sujet_inconnu » inconnue'

def test_phrase_syntaxe_incorrecte_du_corps_nomme_la_ligne():
    assert _phrase('Rappel', 'Bonjour\nD\'A.\n{% if %}', None) == 'ligne 3 du corps, syntaxe incorrecte'

def test_phrase_syntaxe_incorrecte_du_sujet_nomme_la_ligne_du_sujet():
    assert _phrase('{% for x in %}{% endfor %}', 'Bonjour', None) == 'ligne 1 du sujet, syntaxe incorrecte'

def test_phrase_les_morceaux_sont_joints_par_point_virgule_dans_l_ordre_sujet_puis_corps():
    assert _phrase('Rappel {% if %}', 'Bonjour {{ x_inconnue }}', set()) == \
        'ligne 1 du sujet, syntaxe incorrecte ; ligne 1 du corps, variable « x_inconnue » inconnue'

def test_phrase_rendu_impossible_sans_ligne():
    from db.documents import rendre_apercu_email
    apercu = rendre_apercu_email('Rappel', 'Bonjour {{ 1 / 0 }}', {})
    assert apercu['erreur'] == 'corps, rendu impossible'
    assert apercu['sujet'] == '' and apercu['corps'] == ''

def test_phrase_modele_sain_est_vide():
    assert _phrase('Rappel {{ a }}', 'Bonjour {{ a }}', {'a'}) == ''

def test_le_texte_d_une_exception_de_rendu_n_est_jamais_recopie():
    from db.documents import rendre_apercu_email

    class _Objet:
        def boum(self):
            raise ValueError('texte-secret-de-l-exception-f1b2')

    apercu = rendre_apercu_email('Rappel', 'Bonjour {{ objet.boum() }}', {'objet': _Objet()})
    assert apercu['erreur'] == 'corps, rendu impossible'
    assert 'secret' not in apercu['erreur'] and 'ValueError' not in apercu['erreur']
    division = rendre_apercu_email('Rappel', '{{ 1 / 0 }}', {})
    assert division['erreur'] == 'corps, rendu impossible'
    assert 'division' not in division['erreur'].lower() and 'zero' not in division['erreur'].lower()

def test_le_texte_d_une_erreur_de_syntaxe_n_est_jamais_recopie():
    from db.documents import rendre_apercu_email
    apercu = rendre_apercu_email('Rappel', 'Bonjour {{ identite_complete ', {})
    assert apercu['erreur'] == 'ligne 1 du corps, syntaxe incorrecte'
    assert 'unexpected' not in apercu['erreur'].lower() and 'expected' not in apercu['erreur'].lower()

def test_rendre_template_email_ne_recopie_pas_non_plus_l_exception(db_test):
    import sqlite3
    from db.documents import rendre_template_email
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE modeles_email SET sujet = ?, corps = ? WHERE id_modele = 'relance_niveau1'",
                 ('Rappel', 'Bonjour {{ 1 / 0 }}'))
    conn.commit()
    conn.close()
    rendu = rendre_template_email('relance_niveau1', {'identite_complete': "D'A."})
    assert rendu['erreur'] == 'corps, rendu impossible'
    assert rendu['corps'] == '' and rendu['sujet'] == ''

SITES_ATTENDUS = {
    'avis_echeance': {'routes/locatif/avis.py'},
    'alerte_bail': {'routes/locatif/contentieux.py'},
    'relance_niveau1': {'routes/locatif/relances.py'},
    'relance_niveau2': {'routes/locatif/relances.py'},
    'relance_niveau3': {'routes/locatif/relances.py'},
    'quittance': set(),
    'demande_assurance': set(),
}

def _fichiers_de_production():
    for dossier in ('routes', 'services', 'scripts', 'db'):
        for chemin in (RACINE / dossier).rglob('*.py'):
            yield chemin
    for nom in ('helpers.py', 'database.py', 'app.py'):
        if (RACINE / nom).exists():
            yield RACINE / nom

def test_la_table_des_sites_couvre_exactement_les_modeles_par_defaut():
    from db.documents import MODELES_EMAIL_DEFAUT
    assert {m['id_modele'] for m in MODELES_EMAIL_DEFAUT} == set(SITES_ATTENDUS)

def test_chaque_appel_de_rendu_en_production_vise_un_modele_et_un_site_attendus():
    trouves = {}
    for chemin in _fichiers_de_production():
        rel = chemin.relative_to(RACINE).as_posix()
        if rel == 'db/documents.py':
            continue
        source = chemin.read_text(encoding='utf-8', errors='replace')
        appels = re.findall(r'(?<![\w.])rendre_template_email\(([^,)]+)', source)
        for argument in appels:
            argument = argument.strip()
            if re.fullmatch(r"'[a-z_0-9]+'", argument):
                trouves.setdefault(rel, set()).add(argument.strip("'"))
            elif rel == 'routes/locatif/relances.py' and argument == 'id_modele_relance':
                trouves.setdefault(rel, set()).update({'relance_niveau1', 'relance_niveau2', 'relance_niveau3'})
            else:
                trouves.setdefault(rel, set()).add('INCONNU:' + argument)
    attendu = {}
    for id_modele, fichiers in SITES_ATTENDUS.items():
        for fichier in fichiers:
            attendu.setdefault(fichier, set()).add(id_modele)
    assert trouves == attendu, (trouves, attendu)
