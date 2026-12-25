"""Documentation retirée de la version publique."""
import logging
import sqlite3

from werkzeug.exceptions import HTTPException, MethodNotAllowed

_logger = logging.getLogger(__name__)

BLUEPRINTS_INTOUCHABLES = ('parametres',)

MODULES = (
    dict(id='copropriete', libelle='Copropriété',
         blueprints=('copro',), endpoints=(),
         entrees_menu=('controle_syndic',), alertes_categories=()),

    dict(id='compta_ailleurs', libelle='Comptabilité tenue ailleurs',
         blueprints=('comptabilite_import',), endpoints=(),
         entrees_menu=('compta_balances', 'compta_taxe_fonciere', 'compta_cloture', 'compta_faits_cloture'),
         alertes_categories=()),

    dict(id='tva', libelle='TVA',
         blueprints=('tva_controle',), endpoints=(),
         entrees_menu=('tva_controle',), alertes_categories=()),

    dict(id='comptes_entre_entites', libelle='Comptes entre entités',
         blueprints=('comptes_miroir',), endpoints=(),
         entrees_menu=('compta_comptes_miroir',), alertes_categories=()),
)

ENDPOINT_ECRAN_MODULES = 'parametres.parametres_modules'

def cle_parametre(id_module):
    """Documentation retirée de la version publique."""
    return 'module_%s_actif' % id_module

def _module(id_module):
    for m in MODULES:
        if m['id'] == id_module:
            return m
    raise KeyError("Module inconnu : %r" % (id_module,))

def modules_coupes():
    """Documentation retirée de la version publique."""
    from db.core import fetchall
    cles = {cle_parametre(m['id']): m['id'] for m in MODULES}
    if not cles:
        return frozenset()
    try:
        lignes = fetchall(
            "SELECT cle, valeur FROM parametres WHERE cle IN (%s) AND (id_societe IS NULL OR id_societe='')"
            % ','.join('?' * len(cles)), tuple(cles))
    except sqlite3.Error:
        _logger.error("Lecture des modules activés impossible : tous les modules restent actifs", exc_info=True)
        return frozenset()

    return frozenset(cles[ligne['cle']] for ligne in lignes if (ligne['valeur'] or '').strip() == '0')

def module_actif(id_module):
    """Documentation retirée de la version publique."""
    _module(id_module)
    return id_module not in modules_coupes()

def coupes_avec_alertes():
    """Documentation retirée de la version publique."""
    avec_alertes = frozenset(m['id'] for m in MODULES if m['alertes_categories'])
    return modules_coupes() & avec_alertes if avec_alertes else frozenset()

def signature_etat(coupes=None):
    """Documentation retirée de la version publique."""
    return tuple(sorted(modules_coupes() if coupes is None else coupes))

def module_de_la_requete(blueprint, endpoint):
    """Documentation retirée de la version publique."""
    if not endpoint or endpoint == 'static' or blueprint in BLUEPRINTS_INTOUCHABLES:
        return None
    if endpoint.startswith(tuple(b + '.' for b in BLUEPRINTS_INTOUCHABLES)):
        return None
    for m in MODULES:
        if endpoint in m['endpoints'] or (blueprint and any(blueprint == b or blueprint.startswith(b + '.')
                                                            for b in m['blueprints'])):
            return m['id']
    return None

def entrees_masquees(coupes=None):
    """Documentation retirée de la version publique."""
    coupes = modules_coupes() if coupes is None else coupes
    return frozenset(e for m in MODULES if m['id'] in coupes for e in m['entrees_menu'])

def categories_alertes_masquees(coupes=None):
    coupes = modules_coupes() if coupes is None else coupes
    return frozenset(c for m in MODULES if m['id'] in coupes for c in m['alertes_categories'])

def _endpoint_ignorant_la_methode(requete):
    """Documentation retirée de la version publique."""
    from flask import current_app
    if not isinstance(requete.routing_exception, MethodNotAllowed):
        return None
    adaptateur = current_app.url_map.bind_to_environ(requete.environ)
    for methode in requete.routing_exception.valid_methods or ():
        try:
            return adaptateur.match(method=methode)[0]
        except HTTPException:
            continue
    return None

def garde_modules():
    """Documentation retirée de la version publique."""
    from flask import flash, redirect, render_template, request, url_for
    endpoint = request.endpoint or _endpoint_ignorant_la_methode(request)
    blueprint = request.blueprint if request.endpoint else (endpoint or '').rpartition('.')[0]
    id_module = module_de_la_requete(blueprint, endpoint)
    if id_module is None or module_actif(id_module):
        return None
    message = "Le module « %s » est désactivé. Vous pouvez le réactiver ici." % _module(id_module)['libelle']
    from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation
    if est_navigation_unifiee():
        bloc = render_template(
            '_navigation_refus_lien.html', action=request.path, url=url_for(ENDPOINT_ECRAN_MODULES),
            libelle='Ouvrir l\'écran des modules',
            nav_formulaire=request.form.get('nav_formulaire') or request.headers.get('X-Nav-Formulaire', ''))
        return reponse_navigation('refus', messages=[message], formulaire_html=bloc)
    flash(message, 'warning')
    return redirect(url_for(ENDPOINT_ECRAN_MODULES))

def installer_garde(app):
    """Documentation retirée de la version publique."""
    app.before_request(garde_modules)
    app.jinja_env.globals['module_actif'] = module_actif
