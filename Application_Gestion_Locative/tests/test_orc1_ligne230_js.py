"""Documentation retirée de la version publique."""
import json
import os
import re
import shutil
import subprocess

import pytest

from tests import aides_html
from tests.test_orc1_ligne230 import ID_LOCATAIRE, ANNEE_REG, LIGNES_POST, _donnees, _regul_base

HARNAIS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'orc1c_js_form_harness.js')
NODE = shutil.which('node')
pytestmark = pytest.mark.skipif(NODE is None, reason="node absent : le verrou d'execution du script ne peut pas jouer")

T, A, H = 'Travaux agrandissement Zeta', 'Ascenseur Zeta', 'Honoraires syndic Zeta'
ND, DED = 'non_deductible', 'deductible'

def _scripts(html):
    return [s for attributs, s in aides_html.scripts(html) if 'src' not in attributs and s.strip()]

def _pages(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul_base(db_test)
    assert app_test.post("/regularisation/ajouter", data=_donnees()).status_code == 302
    rouverte = app_test.get(f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE_REG}").get_data(as_text=True)
    refus = app_test.post("/regularisation/ajouter", data=_donnees(natures=[ND, ND, DED]))
    assert refus.status_code == 200
    return rouverte, refus.get_data(as_text=True)

def _jouer(tmp_path, pages):
    """Documentation retirée de la version publique."""
    entree = {nom: {'html': html, 'scripts': _scripts(html), 'etapes': etapes} for nom, (html, etapes) in pages.items()}
    fichier = tmp_path / 'entree.json'
    fichier.write_text(json.dumps(entree), encoding='utf-8')
    p = subprocess.run([NODE, HARNAIS, str(fichier)], capture_output=True, timeout=120)
    assert p.returncode == 0, p.stderr.decode('utf-8', errors='replace')[-2000:]
    return json.loads(p.stdout.decode('utf-8'))

def _etat(lignes):
    """Documentation retirée de la version publique."""
    return [(l['libelle'], l['recuperable'], l['nature_postee'], l['choix'], l['choix_desactive']) for l in lignes]

ETAPES_A = [
    {'nom': 'a_rejeu_jinja', 'op': 'charger'},
    {'nom': 'b1_ligne3_non_deductible', 'op': 'select', 'ligne': 2, 'valeur': ND},
    {'nom': 'b2_ligne3_deductible', 'op': 'select', 'ligne': 2, 'valeur': DED},
    {'nom': 'b3_ligne1_deductible', 'op': 'select', 'ligne': 0, 'valeur': DED},
    {'nom': 'b4_ligne1_non_deductible', 'op': 'select', 'ligne': 0, 'valeur': ND},
    {'nom': 'c_cocher_recuperable_ligne1', 'op': 'cocher', 'ligne': 0, 'coche': True},
    {'nom': 'd_decocher_ligne1', 'op': 'cocher', 'ligne': 0, 'coche': False},
    {'nom': 'd2_choix_reactive_fonctionne', 'op': 'select', 'ligne': 0, 'valeur': ND},
    {'nom': 'e_resynchronisation', 'op': 'resync', 'lignes': [
        {'poste': 'Poste A', 'poste_libre': 1, 'poste_parent': '', 'recuperable': 0, 'nature_fiscale': ND,
         'montant_total_syndic': 100, 'quote_part_locataire': 50, 'notes': ''},
        {'poste': 'Poste B', 'poste_libre': 1, 'poste_parent': '', 'recuperable': 1, 'nature_fiscale': ND,
         'montant_total_syndic': 200, 'quote_part_locataire': 70, 'notes': ''},
        {'poste': 'Poste C', 'poste_libre': 1, 'poste_parent': '', 'recuperable': 0,
         'montant_total_syndic': 30, 'quote_part_locataire': 10, 'notes': ''}]},
    {'nom': 'f_ligne_libre', 'op': 'libre'},
    {'nom': 'f2_ligne_libre_decochee', 'op': 'cocher', 'ligne': 3, 'coche': False},
    {'nom': 'f3_ligne_libre_non_deductible', 'op': 'select', 'ligne': 3, 'valeur': ND},
]

@pytest.fixture
def sorties(app_test, db_test, tmp_path):
    rouverte, refus = _pages(app_test, db_test)
    sortie = _jouer(tmp_path, {'rouverte': (rouverte, ETAPES_A), 'refus': (refus, [
        {'nom': 'a_rejeu_jinja', 'op': 'charger'},
        {'nom': 'b_ligne3_non_deductible', 'op': 'select', 'ligne': 2, 'valeur': ND},
        {'nom': 'c_decocher_ascenseur', 'op': 'cocher', 'ligne': 1, 'coche': False},
        {'nom': 'c2_ascenseur_non_deductible', 'op': 'select', 'ligne': 1, 'valeur': ND},
        {'nom': 'c3_ascenseur_recuperable_a_nouveau', 'op': 'cocher', 'ligne': 1, 'coche': True}])})
    sortie['_pages'] = {'rouverte': rouverte, 'refus': refus}
    return sortie

def _etapes(sorties, page):
    return sorties[page]['etapes']

def test_a_rejeu_jinja_page_rouverte_champ_poste_ligne_par_ligne(sorties):
    s = sorties['rouverte']

    principal = [k for k, src in enumerate(_scripts(sorties['_pages']['rouverte'])) if 'function _ajouterLigne' in src]
    assert len(principal) == 1
    assert not [e for e in s['erreurs_scripts'] if e['script'] == principal[0]], s['erreurs_scripts']
    lignes = _etapes(sorties, 'rouverte')['a_rejeu_jinja']
    assert _etat(lignes) == [(T, '0', ND, ND, False), (A, '1', DED, DED, True), (H, '0', DED, DED, False)]
    assert all(l['nb_champs_nature'] == 1 and l['choix_sans_name'] for l in lignes)
    assert [l['aide_cachee'] for l in lignes] == [False, True, False]

    assert [l['titre_colonne'] for l in lignes] == ['Fiscalité'] * 3

    assert [l['libelle_option_nd'] for l in lignes] == ['Non déductible des revenus fonciers'] * 3
    assert [l['aide_texte'] for l in lignes] == [
        'Construction, reconstruction, agrandissement ; cotisation au fonds de travaux. À confirmer par le comptable.'] * 3
    assert all('revenus fonciers' in l['infobulle'] and 'cotisation au fonds de travaux' in l['infobulle'] for l in lignes)

def test_a_rejeu_jinja_page_de_refus_la_ligne_recuperable_est_normalisee_deductible_et_grisee(sorties):
    """Documentation retirée de la version publique."""
    lignes = _etapes(sorties, 'refus')['a_rejeu_jinja']
    assert _etat(lignes) == [(T, '0', ND, ND, False), (A, '1', DED, DED, True), (H, '0', DED, DED, False)]

def test_b_changer_le_choix_change_le_champ_poste_dans_les_deux_sens(sorties):
    e = _etapes(sorties, 'rouverte')
    assert _etat(e['b1_ligne3_non_deductible']) == [(T, '0', ND, ND, False), (A, '1', DED, DED, True), (H, '0', ND, ND, False)]
    assert _etat(e['b2_ligne3_deductible']) == [(T, '0', ND, ND, False), (A, '1', DED, DED, True), (H, '0', DED, DED, False)]
    assert _etat(e['b3_ligne1_deductible']) == [(T, '0', DED, DED, False), (A, '1', DED, DED, True), (H, '0', DED, DED, False)]
    assert _etat(e['b4_ligne1_non_deductible']) == [(T, '0', ND, ND, False), (A, '1', DED, DED, True), (H, '0', DED, DED, False)]

def test_b_page_de_refus_le_choix_agit_aussi(sorties):
    assert _etat(_etapes(sorties, 'refus')['b_ligne3_non_deductible'])[2] == (H, '0', ND, ND, False)

def test_c_cocher_recuperable_desactive_le_choix_et_poste_deductible(sorties):
    ligne = _etapes(sorties, 'rouverte')['c_cocher_recuperable_ligne1'][0]
    assert (ligne['recuperable'], ligne['nature_postee'], ligne['choix'], ligne['choix_desactive']) == ('1', DED, DED, True)
    assert ligne['aide_cachee'] is True and ligne['case_cochee'] is True

def test_d_decocher_reactive_le_choix_et_le_champ_poste_reste_deductible(sorties):
    ligne = _etapes(sorties, 'rouverte')['d_decocher_ligne1'][0]
    assert (ligne['recuperable'], ligne['nature_postee'], ligne['choix'], ligne['choix_desactive']) == ('0', DED, DED, False)
    assert ligne['aide_cachee'] is False and ligne['case_cochee'] is False
    apres = _etapes(sorties, 'rouverte')['d2_choix_reactive_fonctionne'][0]
    assert (apres['nature_postee'], apres['choix'], apres['choix_desactive']) == (ND, ND, False)

def test_d_page_de_refus_normalisee_puis_decochee_le_bailleur_peut_choisir_non_deductible(sorties):
    e = _etapes(sorties, 'refus')
    asc = e['c_decocher_ascenseur'][1]
    assert (asc['recuperable'], asc['nature_postee'], asc['choix_desactive']) == ('0', DED, False)
    assert _etat(e['c2_ascenseur_non_deductible'])[1] == (A, '0', ND, ND, False)
    assert _etat(e['c3_ascenseur_recuperable_a_nouveau'])[1] == (A, '1', DED, DED, True)

def test_e_resynchronisation_rejoue_les_lignes_avec_leur_nature(sorties):
    lignes = _etapes(sorties, 'rouverte')['e_resynchronisation']
    assert not _etapes_erreurs(sorties, 'rouverte')['e_resynchronisation']
    assert _etat(lignes) == [('Poste A', '0', ND, ND, False),
                             ('Poste B', '1', DED, DED, True),
                             ('Poste C', '0', DED, DED, False)]
    assert all(l['nb_champs_nature'] == 1 and l['choix_sans_name'] and l['titre_colonne'] == 'Fiscalité' for l in lignes)

def _etapes_erreurs(sorties, page):
    return sorties[page]['erreurs_etapes']

def test_f_ligne_libre_ajoutee_est_recuperable_deductible_choix_desactive_puis_utilisable(sorties):
    e = _etapes(sorties, 'rouverte')
    nouvelle = e['f_ligne_libre'][3]
    assert (nouvelle['recuperable'], nouvelle['nature_postee'], nouvelle['choix'], nouvelle['choix_desactive']) == ('1', DED, DED, True)
    assert nouvelle['nb_champs_nature'] == 1 and nouvelle['choix_sans_name'] and nouvelle['aide_cachee'] is True
    assert nouvelle['titre_colonne'] == 'Fiscalité'
    assert len(e['f_ligne_libre']) == 4
    decochee = e['f2_ligne_libre_decochee'][3]
    assert (decochee['recuperable'], decochee['nature_postee'], decochee['choix_desactive']) == ('0', DED, False)
    assert e['f3_ligne_libre_non_deductible'][3]['nature_postee'] == ND
