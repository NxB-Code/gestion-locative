"""Documentation retirée de la version publique."""
import html
import html.parser
import json
import re
import shutil
import sqlite3
import subprocess
from datetime import date
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1]
GABARITS = APP_DIR / 'templates'

PEREMPTION_LISTE_BLANCHE = date(2026, 12, 20)

LISTE_BLANCHE = ()

ANCIENNES_CONFIRMATIONS_FLUX = (
    "return confirm('Recaler la chaîne de ce locataire ({{ f['recalage_report']['nb'] }} mois à corriger) ? Aucun loyer ni aucun paiement ne change, aucun rapprochement n est touché ; les reports, totaux appelés, soldes et statuts de tous ses mois sont recalculés.')",
    "return confirm('Marquer payé : enregistrer le reste dû à ce jour, mois antérieurs compris ({{ f['reste_a_ce_jour']|montant_fr }}) ?')",
    "return confirm('Accorder une remise de {{ (f['abandon_reste'])|montant_fr }} ? Le loyer appelé reste inchangé ; la remise est datée d\\'aujourd\\'hui (compte 709).')",
    "return confirm('Annuler la remise de {{ f['remise_accordee']|montant_fr }} ? Le reste sera de nouveau dû.')",
    "return confirm('Recaler la chaîne de ce locataire ({{ f['recalage_report']['nb'] }} mois à corriger) ? Aucun loyer ni aucun paiement ne change ; les reports, totaux appelés, soldes et statuts de tous ses mois sont recalculés.')",
)

COQUILLE_LIGNE_1 = ("aucun rapprochement n est touché", "aucun rapprochement n'est touché")

_DEBUT_ATTRIBUT = re.compile(r'\b(on[a-z]+)\s*=\s*(?:(["\'])|(?=[^\s"\'>]))')
_CONFIRM = re.compile(r'\bconfirm\s*\(')
_TOJSON = re.compile(r'\|\s*tojson\s*$')

def attributs_evenement(source):
    """Documentation retirée de la version publique."""
    return [(ligne, guillemet, valeur, expressions)
            for ligne, _evenement, guillemet, valeur, expressions in lire_attributs(source)]

def lire_attributs(source):
    """Documentation retirée de la version publique."""
    trouves = []
    for debut in _DEBUT_ATTRIBUT.finditer(source):
        evenement = debut.group(1)
        guillemet = debut.group(2) or ''
        i = debut.end()
        expressions = []
        while i < len(source):
            if source.startswith('{{', i):
                fin = source.find('}}', i + 2)
                if fin < 0:
                    break
                expressions.append(source[i + 2:fin])
                i = fin + 2
            elif source.startswith('{%', i):
                fin = source.find('%}', i + 2)
                i = len(source) if fin < 0 else fin + 2
            elif source.startswith('{#', i):
                fin = source.find('#}', i + 2)
                i = len(source) if fin < 0 else fin + 2
            elif guillemet and source[i] == guillemet:
                break
            elif not guillemet and (source[i].isspace() or source[i] == '>'):
                break
            else:
                i += 1
        trouves.append((source.count('\n', 0, debut.start()) + 1, evenement, guillemet,
                        source[debut.end():i], expressions))
    return trouves

_MARQUE = '\x00'
_NOM_SIMPLE = re.compile(r'[A-Za-z_][A-Za-z0-9_.]*')

def _parenthese_fermante(texte):
    """Documentation retirée de la version publique."""
    profondeur = 0
    chaine = None
    i = 0
    while i < len(texte):
        c = texte[i]
        if chaine:
            if c == '\\':
                i += 2
                continue
            if c == chaine:
                chaine = None
        elif c in '\'"':
            chaine = c
        elif c == '(':
            profondeur += 1
        elif c == ')':
            profondeur -= 1
            if profondeur == 0:
                return i
        i += 1
    return -1

def tojson_bien_applique(expression):
    """Documentation retirée de la version publique."""
    texte = expression.strip()
    fin = _TOJSON.search(texte)
    if not fin:
        return False
    corps = texte[:fin.start()].rstrip()
    if _NOM_SIMPLE.fullmatch(corps):
        return True
    return corps.startswith('(') and _parenthese_fermante(corps) == len(corps) - 1

def squelette_javascript(valeur):
    """Documentation retirée de la version publique."""
    sortie = []
    i = 0
    while i < len(valeur):
        if valeur.startswith('{{', i):
            fin = valeur.find('}}', i + 2)
            sortie.append(_MARQUE)
            if fin < 0:
                break
            i = fin + 2
        elif valeur.startswith('{%', i) or valeur.startswith('{#', i):
            fin = valeur.find('%}' if valeur[i + 1] == '%' else '#}', i + 2)
            i = len(valeur) if fin < 0 else fin + 2
        else:
            sortie.append(valeur[i])
            i += 1
    return ''.join(sortie)

def anomalie_javascript(squelette):
    """Documentation retirée de la version publique."""
    profondeur = 0
    chaine = None
    i = 0
    while i < len(squelette):
        c = squelette[i]
        if chaine:
            if c == '\\':
                if squelette[i + 1:i + 2] == _MARQUE:
                    return 'valeur de page posée DANS une chaîne JavaScript'
                i += 2
                continue
            if c == _MARQUE:
                return 'valeur de page posée DANS une chaîne JavaScript'
            if c == chaine:
                chaine = None
        elif c in '\'"`':
            chaine = c
        elif c == '(':
            profondeur += 1
        elif c == ')':
            profondeur -= 1
            if profondeur < 0:
                return 'parenthèses déséquilibrées dans le JavaScript'
        i += 1
    if chaine:
        return 'chaîne JavaScript qui ne se ferme pas (attribut tronqué par une apostrophe ?)'
    if profondeur:
        return 'parenthèses déséquilibrées dans le JavaScript'
    return None

def _motif_de_faute(guillemet, valeur, expressions):
    if not guillemet:

        return 'attribut sans guillemets avec une valeur de page'
    for expression in expressions:
        if not _TOJSON.search(expression.strip()):
            return 'valeur non protégée par |tojson'
        if not tojson_bien_applique(expression):
            return '|tojson mal appliqué : il doit porter sur le texte entier, entre parenthèses'
    anomalie = anomalie_javascript(squelette_javascript(valeur))
    if anomalie:
        return anomalie
    if guillemet == '"':
        return 'attribut entre guillemets doubles avec |tojson'
    return None

def fautes_confirmation(source):
    """Documentation retirée de la version publique."""
    fautes = []
    for ligne, guillemet, valeur, expressions in attributs_evenement(source):
        if not _CONFIRM.search(valeur) or not expressions:
            continue
        motif = _motif_de_faute(guillemet, valeur, expressions)
        if motif:
            fautes.append((ligne, motif, valeur))
    return fautes

def _fautes_des_gabarits():
    toutes = []
    for chemin in sorted(GABARITS.rglob('*.html')):
        nom = chemin.relative_to(GABARITS).as_posix()
        for ligne, motif, valeur in fautes_confirmation(chemin.read_text(encoding='utf-8')):
            toutes.append((nom, ligne, motif, valeur))
    return toutes

def _expressions(texte):
    return tuple(e.strip() for e in re.findall(r'\{\{(.*?)\}\}', texte, re.S))

def _couvre(entree, nom, valeur):
    """Documentation retirée de la version publique."""
    return entree[0] == nom and entree[1] in valeur and _expressions(entree[1]) == _expressions(valeur)

def _entree_de(nom, valeur):
    """Documentation retirée de la version publique."""
    couvrantes = [e for e in LISTE_BLANCHE if _couvre(e, nom, valeur)]
    return couvrantes[0] if len(couvrantes) == 1 else None

def test_aucune_confirmation_de_gabarit_ne_porte_une_valeur_non_protegee():
    """Documentation retirée de la version publique."""
    hors_liste = [(nom, ligne, motif, valeur[:90]) for nom, ligne, motif, valeur in _fautes_des_gabarits()
                  if _entree_de(nom, valeur) is None]
    assert hors_liste == [], (
        "Confirmation(s) à convertir en onsubmit='return confirm({{ texte|tojson }})' : " + repr(hors_liste))

def test_la_liste_blanche_est_fermee_et_vide_aucune_faute_dans_les_gabarits():
    """Documentation retirée de la version publique."""
    fautes = _fautes_des_gabarits()
    assert len(LISTE_BLANCHE) == 0
    assert [e[0] for e in LISTE_BLANCHE].count('flux_liste.html') == 0
    assert [e[0] for e in LISTE_BLANCHE].count('fiscal_2072.html') == 0
    assert fautes == [], [(nom, ligne, motif) for nom, ligne, motif, _valeur in fautes]
    for entree in LISTE_BLANCHE:
        nom, extrait, raison = entree
        assert raison.strip(), f'{nom} : une entrée sans raison'
        trouvees = [f for f in fautes if _couvre(entree, f[0], f[3])]
        assert len(trouvees) == 1, (
            f"Entrée périmée ou ambiguë ({nom}, « {extrait[:50]} ») : {len(trouvees)} occurrence(s) fautive(s) ; "
            "corrigée ou modifiée dans le gabarit (une valeur ajoutée ou retirée) ? alors retirez ou mettez à jour l'entrée.")

    for nom, _ligne, _motif, valeur in fautes:
        assert len([e for e in LISTE_BLANCHE if _couvre(e, nom, valeur)]) <= 1

ENTREE_TEMOIN = ('flux_liste.html', "Annuler la remise de {{ f['remise_accordee']|montant_fr }}",
                 "témoin de la couverture : l'ancienne ligne de master a98ffbff1, liste réelle vide")

def test_une_valeur_ajoutee_dans_une_ligne_couverte_n_est_plus_couverte(monkeypatch):
    """Documentation retirée de la version publique."""
    ancre = "Annuler la remise de {{ f['remise_accordee']|montant_fr }} ?"
    source = '<form method="post"\n      onsubmit="' + ANCIENNES_CONFIRMATIONS_FLUX[3] + '"></form>'
    assert source.count(ancre) == 1

    def hors_liste(texte):
        return [f for f in fautes_confirmation(texte) if _entree_de('flux_liste.html', f[2]) is None]

    assert len(hors_liste(source)) == 1
    monkeypatch.setitem(globals(), 'LISTE_BLANCHE', (ENTREE_TEMOIN,))
    assert hors_liste(source) == []
    ajoutee = source.replace(ancre, "Annuler la remise de {{ f['remise_accordee']|montant_fr }} pour {{ f['identite'] }} ?")
    fautes = hors_liste(ajoutee)
    assert len(fautes) == 1 and "f['identite']" in fautes[0][2]

    texte = source.replace(ancre, "Annuler la remise de {{ f['remise_accordee']|montant_fr }} (définitif) ?")
    assert hors_liste(texte) == []

def liste_blanche_perimee(aujourdhui, liste=None):
    """Documentation retirée de la version publique."""
    liste = LISTE_BLANCHE if liste is None else liste
    return aujourdhui >= PEREMPTION_LISTE_BLANCHE and len(liste) > 0

def test_la_liste_blanche_est_vide_a_partir_du_20_decembre_2026():
    assert not liste_blanche_perimee(date.today()), (
        "La liste blanche des confirmations doit être vide à partir du 20/12/2026 : toute entrée est à convertir.")

def test_peremption_les_dates_de_part_et_d_autre_du_20_decembre():
    """Documentation retirée de la version publique."""
    temoin = (ENTREE_TEMOIN,)
    assert liste_blanche_perimee(date(2026, 12, 20), temoin) is True
    assert liste_blanche_perimee(date(2027, 1, 5), temoin) is True
    assert liste_blanche_perimee(date(2026, 12, 19), temoin) is False
    assert liste_blanche_perimee(date(2026, 12, 20)) is False and liste_blanche_perimee(date(2027, 1, 5)) is False
    assert PEREMPTION_LISTE_BLANCHE == date(2026, 12, 20)

def test_les_cinq_confirmations_converties_disent_le_meme_message_qu_avant(app_test):
    """Documentation retirée de la version publique."""
    source = (GABARITS / 'flux_liste.html').read_text(encoding='utf-8')
    nouvelles = [(evenement, guillemet, valeur) for _l, evenement, guillemet, valeur, expressions in lire_attributs(source)
                 if _CONFIRM.search(valeur) and expressions]
    assert len(nouvelles) == len(ANCIENNES_CONFIRMATIONS_FLUX) == 5
    contexte = {'f': {'recalage_report': {'nb': 3}, 'reste_a_ce_jour': 123456, 'abandon_reste': 37, 'remise_accordee': 37}}

    def message(evenement, guillemet, valeur):
        (_balise, _evt, code), = confirmations_de(_rendre(f'<form {evenement}={guillemet}{valeur}{guillemet}></form>', contexte))
        sortie = executer_dans_node(code)
        assert sortie['erreur'] is None and len(sortie['messages']) == 1 and sortie['resultat'] is False, (code, sortie)
        return sortie['messages'][0]

    for rang, ((evenement, guillemet, valeur), ancienne) in enumerate(zip(nouvelles, ANCIENNES_CONFIRMATIONS_FLUX)):
        assert (evenement, guillemet) == ('onsubmit', "'")
        attendu = message('onsubmit', '"', ancienne)
        if rang == 0:
            assert attendu.count(COQUILLE_LIGNE_1[0]) == 1
            attendu = attendu.replace(*COQUILLE_LIGNE_1)
        assert message(evenement, guillemet, valeur) == attendu

FAUTIF_SIMPLE = '''<form onsubmit="return confirm('Envoyer à {{ imp['email_contact'] }} ?')">'''
FAUTIF_SUR_PLUSIEURS_LIGNES = '''<form class="x"
   onsubmit="return confirm('Ouvrir pour {{ nom }} ?\\n\\nSuite')"
   data-y="{{ z }}">'''
FAUTIF_AVEC_GUILLEMET_DANS_JINJA = (
    '''<button onclick="return confirm('Confirmer {{ loc['identite_complete']|replace("'","\\\\'") }} ?')">''')
FAUTIF_TOJSON_ENTRE_GUILLEMETS_DOUBLES = '''<form onsubmit="return confirm({{ texte|tojson }})">'''
FAUTIF_DEUXIEME_EXPRESSION = (
    '''<form onsubmit='return confirm({{ a|tojson }} + "{{ b }}")'>''')
SUR = '''<form onsubmit='return confirm({{ ("Envoyer à " ~ nom ~ " ?")|tojson }})'>'''
SUR_SANS_VALEUR = '''<form onsubmit="return confirm('Archiver ce bail ?')">'''
SUR_HORS_CONFIRMATION = '''<form onsubmit="return verifier('{{ nom }}')" data-x="confirm(">'''

@pytest.mark.parametrize('source', [
    FAUTIF_SIMPLE, FAUTIF_SUR_PLUSIEURS_LIGNES, FAUTIF_AVEC_GUILLEMET_DANS_JINJA,
    FAUTIF_TOJSON_ENTRE_GUILLEMETS_DOUBLES, FAUTIF_DEUXIEME_EXPRESSION],
    ids=['simple', 'plusieurs_lignes', 'guillemet_dans_jinja', 'tojson_guillemets_doubles', 'deuxieme_expression'])
def test_temoin_positif_le_detecteur_voit_une_chaine_fautive(source):
    assert len(fautes_confirmation(source)) == 1

@pytest.mark.parametrize('source', [SUR, SUR_SANS_VALEUR, SUR_HORS_CONFIRMATION], ids=['tojson', 'texte_fixe', 'hors_confirm'])
def test_temoin_negatif_le_detecteur_laisse_passer_un_motif_sur(source):
    assert fautes_confirmation(source) == []

def test_temoin_l_attribut_est_lu_entier_sur_plusieurs_lignes():
    (ligne, guillemet, valeur, expressions), = attributs_evenement(FAUTIF_SUR_PLUSIEURS_LIGNES)
    assert ligne == 2 and guillemet == '"'
    assert 'Suite' in valeur and expressions == [' nom ']

FORMES_FAUTIVES = {
    'filtre_e': '''<form onsubmit="return confirm('À {{ nom|e }} ?')">''',
    'filtre_safe': '''<form onsubmit="return confirm('À {{ nom|safe }} ?')">''',
    'onchange': '''<select onchange="if (confirm('Changer pour {{ nom }} ?')) this.form.submit()">''',
    'onclick': '''<button onclick="return confirm('Sortie de {{ nom }} ?')">''',
    'delimiteur_simple': '''<form onsubmit='return confirm("À {{ nom }} ?")'>''',
    'confirm_espace': '''<form onsubmit="return confirm ('À {{ nom }} ?')">''',
    'window_confirm': '''<form onsubmit="return window.confirm('À {{ nom }} ?')">''',
    'plusieurs_lignes': '<form class="x"\n   onsubmit="return confirm(\'Envoyer à\n{{ nom }} ?\')"\n   data-y="1">',
    'bloc_jinja_tiret': '''<form onsubmit="return confirm('À{%- if nom %} {{ nom }}{%- endif %} ?')">''',
    'tojson_puis_safe': '''<form onsubmit='return confirm({{ nom|tojson|safe }})'>''',
    'tojson_puis_concat_brute': '''<form onsubmit='return confirm({{ a|tojson }} + " de " + {{ y }})'>''',
    'tojson_puis_concat_chaine': '''<form onsubmit="return confirm({{ a|tojson }} + ' ' + '{{ y }}')">''',
    'tojson_suivi_d_un_tilde': '''<form onsubmit='return confirm({{ a|tojson ~ b }})'>''',

    'sans_guillemets': '''<button onclick=confirm('{{nom}}')>''',
    'sans_guillemets_meme_avec_tojson': '''<form onsubmit=confirm({{ ("Envoyer à " ~ nom)|tojson }})>''',
    'sans_guillemets_apres_espaces_autour_du_egal': '''<form onsubmit = confirm('{{ nom }}') class=x>''',
}

@pytest.mark.parametrize('ident', list(FORMES_FAUTIVES))
def test_temoin_positif_r3_le_detecteur_voit_la_forme_fautive(ident):
    assert len(fautes_confirmation(FORMES_FAUTIVES[ident])) == 1, FORMES_FAUTIVES[ident]

FORMES_QUI_PASSAIENT = {

    'concat_sans_parentheses': '''<form onsubmit='return confirm({{ "Envoyer à " ~ nom|tojson }})'>''',
    'conditionnelle_sans_parentheses': (
        '''<form onsubmit='return confirm({{ ("Envoyer à " ~ nom) if nom else "?"|tojson }})'>'''),

    'tojson_dans_une_chaine_js': '''<form onsubmit='return confirm("Envoyer à {{ nom|tojson }} ?")'>''',

    'apostrophe_qui_ferme_l_attribut': (
        '''<form onsubmit='return confirm({{ nom|tojson }} + " : supprimer l'avis ?")'>'''),

    'attribut_sans_guillemets': '''<button onclick=confirm('{{nom}}')>''',
}

def test_attribut_sans_guillemets_est_lu_jusqu_a_l_espace_ou_au_chevron():
    (ligne, evenement, guillemet, valeur, expressions), = lire_attributs(
        '''<button onclick=confirm('{{ a b }}') class=x>''')
    assert (ligne, evenement, guillemet, valeur, expressions) == (1, 'onclick', '', "confirm('{{ a b }}')", [' a b '])
    (_l, _e, guillemet2, valeur2, _x), = lire_attributs('''<a onclick=go()>texte</a>''')
    assert guillemet2 == '' and valeur2 == 'go()'

def test_attribut_sans_guillemets_ni_valeur_de_page_n_est_pas_une_faute():
    assert fautes_confirmation('''<button onclick=confirm(1)>''') == []
    assert fautes_confirmation('''<a href="{{ nav_url('x', onglet=id_onglet) }}">''') == []

def _rendre(gabarit, contexte):
    import app as module_app
    with module_app.app.test_request_context():
        return module_app.app.jinja_env.from_string(gabarit).render(**contexte)

@pytest.mark.parametrize('ident', list(FORMES_QUI_PASSAIENT))
def test_temoin_positif_r3_la_chaine_casse_dans_node_et_le_detecteur_la_voit(ident, app_test):
    source = FORMES_QUI_PASSAIENT[ident]
    rendu = _rendre(source, {'nom': NOM, 'a': NOM})
    trouvees = confirmations_de(rendu)
    assert trouvees, rendu
    sorties = [executer_dans_node(code) for _balise, _evenement, code in trouvees]

    assert any(s['erreur'] or len(s['messages']) != 1 for s in sorties), (ident, sorties)

    assert len(fautes_confirmation(source)) == 1, (ident, sorties)

REGRESSIONS_SUR_GABARITS = {
    'R19_parentheses_retirees': (
        'relances_liste.html',
        r'''{{ ("Envoyer la relance par email à " ~ imp['email_contact'] ~ " ?")|tojson }}''',
        r'''{{ "Envoyer la relance par email à " ~ imp['email_contact'] ~ " ?"|tojson }}'''),
    'R20_parentheses_retirees_backup': (
        'backup.html',
        r'''{{ ("Supprimer définitivement la sauvegarde « " ~ s['nom'] ~ " » ?\n\nCette action est irréversible.")|tojson }}''',
        r'''{{ "Supprimer définitivement la sauvegarde « " ~ s['nom'] ~ " » ?\n\nCette action est irréversible."|tojson }}'''),
    'R21_tojson_dans_une_chaine_js': (
        'contentieux_detail.html',
        r'''confirm({{ ("Escalader vers : " ~ niveau_suivant['label'] ~ " ?")|tojson }})''',
        r'''confirm("Escalader vers : {{ niveau_suivant['label']|tojson }} ?")'''),
    'R22_texte_sorti_de_jinja_apostrophe': (
        'flux_paiement.html',
        r'''confirm({{ ("Supprimer ce paiement de " ~ (p.montant_paye|montant_fr) ~ " ? L'encaissé du loyer sera recalculé.")|tojson }})''',
        r'''confirm({{ ("Supprimer ce paiement de " ~ (p.montant_paye|montant_fr) ~ " ?")|tojson }} + " L'encaissé du loyer sera recalculé.")'''),
}

@pytest.mark.parametrize('ident', list(REGRESSIONS_SUR_GABARITS))
def test_temoin_positif_r3_une_regression_du_motif_sur_le_vrai_gabarit_est_vue(ident):
    nom, ancre, fautif = REGRESSIONS_SUR_GABARITS[ident]
    source = (GABARITS / nom).read_text(encoding='utf-8')
    assert source.count(ancre) == 1, f'{nom} : ancre trouvée {source.count(ancre)} fois'
    assert fautes_confirmation(source) == []
    fautes = fautes_confirmation(source.replace(ancre, fautif))
    assert len(fautes) == 1, (ident, fautes)
    assert _entree_de(nom, fautes[0][2]) is None, 'la faute ne doit pas être couverte par la liste blanche'

@pytest.mark.parametrize('expression,attendu', [
    ('("Envoyer à " ~ nom ~ " ?")|tojson', True),
    ('  ( "à " ~ nom )  |  tojson ', True),
    ('message|tojson', True),
    ('copro.message|tojson', True),
    ('("a" if x else "b")|tojson', True),
    ('("Texte (entre parenthèses) l\'avis")|tojson', True),
    ('"à " ~ nom|tojson', False),
    ('("à " ~ nom) if nom else "?"|tojson', False),
    ('(a) if x else (b)|tojson', False),
    ('(a) ~ (b)|tojson', False),
    ('(a))|tojson', False),
    ('((a)|tojson', False),
    ('(a)|upper|tojson', False),
    ('x[\'y\']|tojson', False),
    ('(a)|tojson|safe', False),
    ('(a)', False),
])
def test_tojson_bien_applique_regles(expression, attendu):
    assert tojson_bien_applique(expression) is attendu

@pytest.mark.parametrize('squelette,attendu', [
    ('return confirm(' + _MARQUE + ')', None),
    ('return confirm(' + _MARQUE + ');', None),
    ('if (!confirm(' + _MARQUE + ')) { return false; } this.q("[x]").v = "1"; return true;', None),
    ('return confirm("a ' + _MARQUE + ' b")', 'DANS une chaîne'),
    ("return confirm('a " + _MARQUE + " b')", 'DANS une chaîne'),
    ('return confirm(' + _MARQUE + ' + " : supprimer l', 'ne se ferme pas'),
    ('return confirm(' + _MARQUE, 'parenthèses déséquilibrées'),
    ('return confirm(' + _MARQUE + '))', 'parenthèses déséquilibrées'),
])
def test_anomalie_javascript_regles(squelette, attendu):
    anomalie = anomalie_javascript(squelette)
    if attendu is None:
        assert anomalie is None
    else:
        assert anomalie and attendu in anomalie, anomalie

class _Confirmations(html.parser.HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.trouves = []

    def handle_starttag(self, balise, attributs):
        for nom, valeur in attributs:
            if nom in ('onsubmit', 'onclick') and valeur and _CONFIRM.search(valeur):
                self.trouves.append((balise, nom, valeur))

def confirmations_de(page_html):
    lecteur = _Confirmations()
    lecteur.feed(page_html)
    return lecteur.trouves

def executer_dans_node(code):
    """Documentation retirée de la version publique."""
    node = shutil.which('node')
    assert node, "Node est introuvable : ce verrou exécute le JavaScript réellement rendu, il ne peut pas être ignoré."
    programme = (
        "const entree = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "const messages = [];"
        "let resultat, erreur = null;"
        "try {"
        "  const f = new Function('confirm', entree.code);"
        "  resultat = f(function (m) { messages.push(String(m)); return false; });"
        "} catch (e) { erreur = String(e); }"
        "process.stdout.write(JSON.stringify({messages: messages, resultat: resultat === undefined ? null : resultat, erreur: erreur}));"
    )
    sortie = subprocess.run([node, '-e', programme], input=json.dumps({'code': code}), capture_output=True,
                            encoding='utf-8', timeout=60, check=True)
    return json.loads(sortie.stdout)

def test_temoin_node_voit_l_ancien_motif_casse_et_accepte_le_nouveau():
    """Documentation retirée de la version publique."""
    ancien = html.unescape("return confirm('Envoyer à D&#39;A. ?')")
    casse = executer_dans_node(ancien)
    assert casse['erreur'] and 'SyntaxError' in casse['erreur'] and casse['messages'] == []

    rendu = "return confirm(\"Envoyer à D\\u0027A. ?\")"
    bon = executer_dans_node(rendu)
    assert bon['erreur'] is None and bon['messages'] == ["Envoyer à D'A. ?"] and bon['resultat'] is False

NOM = "D'A."
NOM_B = "O'B."

def _sql(chemin, requete, params=()):
    with sqlite3.connect(chemin) as c:
        c.execute(requete, params)

def _verifier_page(page_html, attendus):
    """Documentation retirée de la version publique."""
    trouvees = confirmations_de(page_html)
    assert trouvees, 'aucune confirmation dans la page rendue'
    executees = []
    for balise, evenement, code in trouvees:
        sortie = executer_dans_node(code)
        assert sortie['erreur'] is None, f'<{balise} {evenement}> ne se compile pas : {sortie["erreur"]} ; code : {code[:140]}'
        assert len(sortie['messages']) == 1, f'la confirmation n\'a pas été posée : {code[:140]}'
        assert sortie['resultat'] is False, 'la fonction doit rendre false quand on refuse'
        executees.append(sortie['messages'][0])
    for extrait in attendus:
        assert any(extrait in m for m in executees), f'aucune confirmation ne porte « {extrait} » : {executees}'
    return executees

LOYER, CHARGES = 60000, 4631
MOIS = ['2026-01', '2026-02', '2026-03']
ID_LOC = 'loc_fonc1c'
COURRIEL = "d'a@example.test"

def _semer(db_path, id_loc=ID_LOC, nom=NOM, courriel=COURRIEL):
    with sqlite3.connect(db_path) as c:
        c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('soc_f1c', 'SCI F1C', 0)")
        c.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                  "VALUES (?, 'soc_f1c', '1 rue F1C', 40.0, 0)", (f'bien_{id_loc}',))
        c.execute(
            "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
            "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture, email_contact, consentement_email) "
            "VALUES (?, ?, ?, '2024-01-01', 'Actif', ?, ?, 0, ?, 1)",
            (id_loc, nom, f'bien_{id_loc}', LOYER, CHARGES, courriel))

def _generer_flux(n=3):
    from db.loyers import generer_flux_mensuels
    for mois in MOIS[:n]:
        generer_flux_mensuels(mois)

def _normal(texte):
    return texte.replace('\xa0', ' ').replace(' ', ' ')

def test_relances_les_trois_confirmations_se_compilent_avec_un_nom_a_apostrophe(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _generer_flux()

    _sql(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur) VALUES (?, ?)", ('envoi_courriels_actif', '1'))
    page = app_test.get('/relances').get_data(as_text=True)
    assert NOM in html.unescape(page)
    messages = _verifier_page(page, [f'à {COURRIEL} ?', NOM])
    assert f'Envoyer la relance par email à {COURRIEL} ?' in messages
    directe = [m for m in messages if m.startswith('Aucune relance envoyée à ce locataire')]
    assert len(directe) == 1
    assert directe[0].startswith(f"Aucune relance envoyée à ce locataire — ouvrir un dossier contentieux directement pour {NOM} ?\n\n")
    assert directe[0].endswith("Confirmez-vous vouloir sauter directement à l'ouverture du dossier contentieux ?")

    _sql(db_test, "INSERT INTO communications (id_locataire, type_communication, date_communication) "
                  "VALUES (?, 'Relance email', '2026-02-05')", (ID_LOC,))
    page2 = app_test.get('/relances').get_data(as_text=True)
    messages2 = _verifier_page(page2, [NOM])
    assert f'Ouvrir un dossier contentieux pour {NOM} ?' in messages2
    assert not [m for m in messages2 if m.startswith('Aucune relance envoyée')]

def test_sortie_la_confirmation_nomme_le_locataire_sans_antislash(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    page = app_test.get(f'/locataires/{ID_LOC}/sortie').get_data(as_text=True)
    messages = _verifier_page(page, [NOM])
    assert f'Confirmer la sortie de {NOM} ?' in messages
    assert not [m for m in messages if '\\' in m]

def test_sortie_un_antislash_devant_l_apostrophe_ne_ferme_pas_la_chaine(db_test, app_test):
    """Documentation retirée de la version publique."""
    nom = "D\\'A."
    _semer(db_test, id_loc='loc_fonc1c_b', nom=nom)
    page = app_test.get('/locataires/loc_fonc1c_b/sortie').get_data(as_text=True)
    messages = _verifier_page(page, [nom])
    assert f'Confirmer la sortie de {nom} ?' in messages

def test_avis_la_confirmation_d_envoi_nomme_le_courriel_a_apostrophe(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _sql(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur) VALUES (?, ?)", ('envoi_courriels_actif', '1'))
    reponse = app_test.get(f'/avis/{ID_LOC}?mois=2026-03')
    assert reponse.status_code == 200
    messages = _verifier_page(reponse.get_data(as_text=True), [COURRIEL])
    assert f"Envoyer l'avis d'échéance par email à {COURRIEL} ?" in messages

def test_quittance_envoyer_la_confirmation_nomme_le_courriel_a_apostrophe(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import ajouter_paiement_detail
    _semer(db_test)
    _generer_flux(1)
    for cle, valeur in (('smtp_host', 'smtp.example.test'), ('smtp_user', 'bailleur@example.test'),
                        ('envoi_courriels_actif', '1')):
        _sql(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur) VALUES (?, ?)", (cle, valeur))
    tx =f'Q-{MOIS[0]}-{ID_LOC}'
    ajouter_paiement_detail(tx, f'{MOIS[0]}-15', LOYER + CHARGES, 'Virement', 'REF-F1C', '',
                            autoriser_trop_percu=True, autoriser_date_future=True)
    reponse = app_test.get(f'/quittances/{tx}/envoyer')
    assert reponse.status_code == 200
    messages = _verifier_page(reponse.get_data(as_text=True), [COURRIEL])
    assert f'Envoyer ce document à {COURRIEL} ?' in messages

from tests.test_revision_irl_serie import contrat, horloge_fixee   # noqa: E402,F401  (fixtures importées nommément)

def test_revision_la_confirmation_nomme_le_locataire_et_le_loyer(contrat, app_test):
    """Documentation retirée de la version publique."""
    _sql(contrat, "UPDATE locataires SET identite_complete = ? WHERE id_locataire = 'LA'", (NOM,))
    page = app_test.get('/revision').get_data(as_text=True)
    messages = [_normal(m) for m in _verifier_page(page, [NOM])]
    assert f"Appliquer 1 040,00 € à {NOM} ?" in messages

def test_node_introuvable_fait_echouer_par_assertion_et_jamais_ignorer(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(shutil, 'which', lambda *args, **kwargs: None)
    try:
        executer_dans_node("return 1")
    except AssertionError as erreur:
        assert 'Node est introuvable' in str(erreur)
        return
    except BaseException as autre:
        pytest.fail(f"Node absent doit lever une AssertionError, pas {type(autre).__name__} : {autre}")
    pytest.fail("Node absent : aucune exception levée, le verrou serait exécuté sans moteur")
