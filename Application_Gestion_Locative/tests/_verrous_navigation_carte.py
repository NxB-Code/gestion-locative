"""Documentation retirée de la version publique."""
from collections import Counter
import re

LECTURES_HASH = {
    'lireEtatUrl': ('const brut = String(location.hash || "");',),
    'ecrireHashProgramme': (
        'if (location.hash !== hash) ecrireHistorique(null, location.pathname + location.search + hash, true);',
    ),
    'autoriserReponse': (
        '|| location.hash !== intention.historique.hashCible)) return false;',
    ),
    'surChangementHash': (
        '&& navigationHistoriqueFiche.positionCible === ciblePosition && navigationHistoriqueFiche.hashCible === location.hash) return;',
        'cadre: ficheInterne, origine: origine, positionCible: ciblePosition, hashCible: location.hash',
        'const hashCourant = location.hash || "";',
    ),
    'appliquerEtatUrl': (
        'etatUrlApplique = location.hash || "";',
        'if (location.hash) {',
    ),
}
DISPATCH_HISTORIQUE = "history[ajouter ? 'pushState' : 'replaceState'](prochain, '', url);"
APPELS_HISTORIQUE = {

    'regrouperDestinations': ('ecrireHistorique(null, location.href, true);',),
    'ecrireHashProgramme': LECTURES_HASH['ecrireHashProgramme'],
    'nettoyerHash': ('ecrireHistorique(null, location.pathname + location.search, false);',),
    'restaurerHistoriqueFiche': (
        'ecrireHistorique({ carteFiche: ficheInterneUrl }, location.pathname + location.search + origine.hash, false);',
    ),
    'transmettreEtatCarte': (
        'ecrireHistorique(history.state, location.pathname + location.search + hash, false);',
    ),
    'chargerFicheInterne': (
        'if (ajouterHistorique || resultatDistinct) ecrireHistorique({ carteFiche: finale.href }, location.href, true);',
    ),
    'recevoirNavigationFiche': (
        'ecrireHistorique({ carteFiche: url.href }, location.href, false);',
    ),
    'rafraichirCarte': (
        'if (ajouterHistorique) ecrireHistorique(etat, url.href, true);',
        'else ecrireHistorique(etat, url.href, false);',
    ),
    'surChangementHash': (
        'ecrireHistorique({ carteFiche: ficheInterneUrl }, location.pathname + location.search + etatUrlApplique, false);',
    ),
}
APPELS_HORS_FONCTIONS = {
    'initialisation_inline': "if (modeDetail === 'inline') ecrireHistorique(history.state, location.href, false);",
    'retour_fiche_vers_carte': 'ecrireHistorique(null, location.href, true);',
}

def _corps_fonction(code, nom):

    declarations = list(re.finditer(
        r'^(?P<indent>[ \t]*)(?:async )?function ' + re.escape(nom) + r'\([^\n]*\) \{\r?$',
        code, re.M))
    assert len(declarations) == 1, f'Déclaration unique attendue : {nom}'
    declaration = declarations[0]
    fin = re.search(r'^' + re.escape(declaration['indent']) + r'\}\r?$', code[declaration.end():], re.M)
    assert fin is not None, f'Fermeture attendue : {nom}'
    return code[declaration.end():declaration.end() + fin.start()]

def _lignes(code, motif):
    return tuple(ligne.strip() for ligne in code.splitlines() if motif in ligne)

def _compact(code):
    return ' '.join(code.split())

def verifier_verrous_navigation_carte(code_js):
    for nom, attendues in LECTURES_HASH.items():
        assert _lignes(_corps_fonction(code_js, nom), 'location.hash') == attendues, nom

    inventaire_hash = [ligne for lignes in LECTURES_HASH.values() for ligne in lignes]
    sans_blocs = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), code_js, flags=re.S)
    lignes_de_code = tuple(
        ligne for ligne in _lignes(sans_blocs, 'location.hash')
        if not ligne.startswith('//'))
    assert Counter(lignes_de_code) == Counter(inventaire_hash)

    chargement = _corps_fonction(code_js, 'chargerFicheInterne')
    assert 'function autoriserReponse() {' in chargement
    autorisation = _compact(_corps_fonction(code_js, 'autoriserReponse'))
    assert 'if (numero !== requeteFiche || ficheInterne !== cadreAvant) return false;' in autorisation
    assert ("if (intention.historique && (navigationHistoriqueFiche !== intention.historique "
            "|| (history.state && history.state.cartePosition) !== intention.historique.positionCible "
            "|| location.hash !== intention.historique.hashCible)) return false;") in autorisation
    changement = _compact(_corps_fonction(code_js, 'surChangementHash'))
    assert ("if (event && event.type === 'hashchange' && navigationHistoriqueFiche "
            "&& navigationHistoriqueFiche.positionCible === ciblePosition "
            "&& navigationHistoriqueFiche.hashCible === location.hash) return;") in changement
    assert ("ouvrirFicheInterne(history.state.carteFiche, false, event, { cadre: ficheInterne, "
            "origine: origine, positionCible: ciblePosition, hashCible: location.hash });") in changement

    writer = _compact(_corps_fonction(code_js, 'ecrireHistorique'))
    assert writer == _compact("""
        if (ajouter && Number.isInteger(history.state && history.state.cartePosition)) positionHistorique = history.state.cartePosition;
        if (ajouter) positionHistorique += 1;
        const precedent = ajouter ? {} : (history.state || {});
        const prochain = Object.assign({}, precedent, etat || {}, { cartePosition: positionHistorique });
        if (!etat || !Object.prototype.hasOwnProperty.call(etat, 'carteFiche')) delete prochain.carteFiche;
        history[ajouter ? 'pushState' : 'replaceState'](prochain, '', url);
    """)
    assert _lignes(code_js, 'pushState') == (DISPATCH_HISTORIQUE,)
    assert _lignes(code_js, 'replaceState') == (DISPATCH_HISTORIQUE,)

    for nom, attendus in APPELS_HISTORIQUE.items():
        assert _lignes(_corps_fonction(code_js, nom), 'ecrireHistorique(') == attendus, nom
    inventaire_appels = ['function ecrireHistorique(etat, url, ajouter) {', *APPELS_HORS_FONCTIONS.values()]
    inventaire_appels.extend(ligne for lignes in APPELS_HISTORIQUE.values() for ligne in lignes)
    assert Counter(_lignes(code_js, 'ecrireHistorique(')) == Counter(inventaire_appels)
    assert _compact("""
        detailContainerInline.querySelector(".carto-fiche-retour").addEventListener("click", function (event) {
          event.stopPropagation();
          fermerFicheInterne();
          ecrireHistorique(null, location.href, true);
        });
    """) in _compact(code_js)
