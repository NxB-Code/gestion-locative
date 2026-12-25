"""Documentation retirée de la version publique."""
import re
import sqlite3
from dataclasses import dataclass, replace
from datetime import date
from types import SimpleNamespace
from urllib.parse import quote, urlencode

from flask import Blueprint, abort, current_app, flash, make_response, redirect, render_template, request, url_for
from werkzeug.routing import BuildError

from db import declarations_deposees as dd
from db import entites
from db import faits_declares as fd
from db.core import get_db_context
from db.fiscal import controle_liasse as cl
from db.fiscal import d2072_balance as a72
from db.fiscal.liasse import declaration_2072 as d2
from db.fiscal.liasse.controle_releve import ErreurComparaison, LIBELLES_ETATS, RAISONS_NON_COMPARABLE
from db.fiscal.liasse.correspondance import ErreurCorrespondance, charger_correspondance, presentations_disponibles
from db.fiscal_preparation import regime_effectif
from db.formes_juridiques import NATURES_SANS_2072, nature_fiscale_entite
from db.operations import NATURE_BASE_PREUVE_2025, PARAM_NATURE_BASE, base_de_preuve_courante
from db.releves_liasse import (RefusReleve, annuler_releve, cases_en_vigueur, creer_releve, enregistrer_cases, jeton_etat, refus_plancher,
                               releve_en_vigueur)

bp = Blueprint('controle_liasse', __name__, url_prefix='/controle-liasse')

_RE_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_MOINS = '−'

TITRES_PRESENTATION = {'cerfa': 'Formulaire officiel (cerfa)', 'cabinet': 'Présentation du cabinet'}
PHRASE_ECHEC = ("Le contrôle n'a pas pu être fait : une incohérence a été détectée dans le relevé ou dans le recalcul. "
                "Rien n'a été modifié.")
PHRASE_CORRESPONDANCE = ("Le contrôle n'a pas pu être fait : la table de correspondance de cette présentation manque "
                         "ou est invalide.")
ISSUE_CORRESPONDANCE_ABSENTE = "Annuler ce relevé et le ressaisir en présentation cerfa"
DEBUT_CORRESPONDANCE_ABSENTE = 'fichier de correspondance absent'
CONSIGNE_BASE_DE_PREUVE = "Ouvrir la base de preuve"
AIDE_BASE_DE_PREUVE = ("Lancez la base de preuve depuis son raccourci, dans le dossier Preuve : c'est une copie de votre base "
                       "dont la saisie commence plus tôt ; elle accepte les périodes qui finissent à partir de sa date de "
                       "démarrage.")
ABSENT_DU_CALCUL = "absent du calcul"
PHRASE_REGISTRE_ILLISIBLE = "Le contrôle des relevés n'a pas pu être préparé : rechargez la page."

PARAMETRE_CARTE = 'carte_interne'
PHRASE_CARTE = "Rien n'a été enregistré : cet écran s'utilise en pleine page. Refaites votre saisie ici."
PHRASE_PLEINE_PAGE = "Cet écran s'utilise en pleine page."
LIEN_PLEINE_PAGE = "Ouvrir en pleine page"

_ANCIEN_NOM = 'liasse' + ' reçue'
_TRADUCTIONS_RELEVE = ((f"d'une {_ANCIEN_NOM}", "d'un relevé"), (f"Une {_ANCIEN_NOM}", 'Un relevé'), (f"une {_ANCIEN_NOM}", 'un relevé'),
                       (f"Cette {_ANCIEN_NOM}", 'Ce relevé'), (f"cette {_ANCIEN_NOM}", 'ce relevé'), (f"de la {_ANCIEN_NOM}", 'du relevé'),
                       (f"La {_ANCIEN_NOM}", 'Le relevé'), (f"la {_ANCIEN_NOM}", 'le relevé'), (_ANCIEN_NOM, 'relevé'))

_ACCORDS_RELEVE = (("Un relevé est déjà saisie", "Un relevé est déjà saisi"), ("complétez-la, ou annulez-la", "complétez-le, ou annulez-le"),
                   ("Ce relevé est déjà annulée", "Ce relevé est déjà annulé"), ("Ce relevé est annulée : elle ne reçoit", "Ce relevé est annulé : il ne reçoit"))

ISSUES_REFUS = {
    'plancher': ('', ''), 'doublon': ("Voir le relevé déjà saisi", 'voir'), 'societe': ("Choisir la société dans le registre", 'registre'),
    'nature': ("Choisir la déclaration dans le registre", 'registre'), 'presentation': ("Revenir à la page de contrôle", 'voir'),
    'dates': ("Choisir la période dans le registre", 'registre'), 'annule': ("Revenir à la page de contrôle", 'voir'),
    'montant': ("Corriger le montant ci-dessous", ''), 'code': ("Corriger le code ci-dessous", ''),
    'code_de_la_grille': ("Saisir la case à sa ligne de la grille", ''), 'ligne_libre_incomplete': ("Compléter ou vider la ligne", ''),
    'portee': ("Revenir à la page de contrôle", 'voir'), 'perime': ("Revenir à la page de contrôle", 'voir'),
    'course': ("Revenir à la page de contrôle", 'voir'), 'variante': ("Revenir à la page de contrôle", 'voir'),
    'note': ("Raccourcir la note", ''), 'libelle': ("Raccourcir le libellé", ''), 'case_double': ("Retirer la ligne en double", '')}

EXCEPTIONS_DU_CONTROLE = (cl.ErreurLiasse, ErreurCorrespondance, ErreurComparaison, d2.ErreurEntrees, AssertionError, sqlite3.Error)
CLASSES_ETAT = {'concorde': 'bg-success', 'egal_incertain': 'bg-info text-dark', 'arrondi_du_recu': 'bg-info text-dark',
                'a_expliquer': 'bg-danger', 'non_comparable': 'bg-secondary', 'releve_seul': 'bg-warning text-dark',
                'calcul_seul': 'bg-warning text-dark', 'non_rapprochee': 'bg-warning text-dark'}

RESERVE_IMMEUBLE_INCONNU = ("Immeuble inconnu du calcul : il a pu être regroupé avec un autre bien, ou séparé, depuis la saisie "
                            "de ce relevé.")

PHRASE_RAISON_GENERIQUE = "le calcul ne donne pas cette case, pour une raison que l'écran ne détaille pas"
FILTRE_A_REGARDER, FILTRE_TOUTES = 'a_regarder', 'toutes'
LIBELLES_FILTRE = ((FILTRE_A_REGARDER, 'À regarder'), (FILTRE_TOUTES, 'Toutes les cases'))
TITRE_FILTRE = 'Afficher :'
LIBELLES_DECOMPOSITION = ("Écart du total", "Somme des écarts de ses lignes", "Reste")
_RE_REGLE_ENTRE_PARENTHESES = re.compile(r"\s*\(R-[0-9]{3}[^)]*\)")
_RE_REGLE_EN_QUEUE = re.compile(r"\s*:\s*R-[0-9]{3}[A-Za-z0-9-]*\s*$")
_RE_REGLE_EN_TETE = re.compile(r"(?:^\s*|(?<=: ))R-[0-9]{3}[A-Za-z0-9-]*\s*:\s*")
_RE_REGLE = re.compile(r"R-[0-9]{3}")
_RE_LISTE_DE_CODES = re.compile(r"(?<=: )[0-9A-Za-z]+(?:, [0-9A-Za-z]+)+$")
_RE_BIS = re.compile(r"(?<![0-9A-Za-z])([0-9]+)bis(?![0-9A-Za-z])")

@dataclass(frozen=True)
class TexteRefus:
    """Documentation retirée de la version publique."""
    message: str
    consigne: str = ''
    aide: str = ''
    libelle_lien: str = ''
    lien: str = ''

def _date_fr(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"

def dire(texte):
    """Documentation retirée de la version publique."""
    for ancien, nouveau in _TRADUCTIONS_RELEVE + _ACCORDS_RELEVE:
        texte = texte.replace(ancien, nouveau)
    return texte

def code_fr(texte):
    """Documentation retirée de la version publique."""
    return _RE_BIS.sub(r'\1 bis', texte)

def _sans_doublon(trouve):
    return ', '.join(dict.fromkeys(trouve.group(0).split(', ')))

def traduire_raison(ligne):
    """Documentation retirée de la version publique."""
    if ligne.etat == 'egal_incertain':
        return _dire_la_phrase(ligne.avertissement)
    if ligne.raison_code not in RAISONS_NON_COMPARABLE:
        return PHRASE_RAISON_GENERIQUE
    if ligne.raison_code == 'portee_absente' and ligne.raison == 'immeuble inconnu du calcul':
        return RESERVE_IMMEUBLE_INCONNU
    return _dire_la_phrase(ligne.raison)

def _dire_la_phrase(brut):
    """Documentation retirée de la version publique."""
    texte = _RE_REGLE_EN_QUEUE.sub("", _RE_REGLE_ENTRE_PARENTHESES.sub("", _RE_REGLE_EN_TETE.sub("", brut))).strip()
    texte = _RE_LISTE_DE_CODES.sub(_sans_doublon, texte)
    if not texte or _RE_REGLE.search(texte):
        return PHRASE_RAISON_GENERIQUE
    return code_fr(texte)

def texte_etat(ligne):
    """Documentation retirée de la version publique."""
    base = LIBELLES_ETATS[ligne.etat]
    if ligne.etat == 'non_comparable' and ligne.raison:
        return f"{base} : {traduire_raison(ligne)}"
    if ligne.etat == 'egal_incertain' and ligne.avertissement:
        return f"{base} : {traduire_raison(ligne)}"
    return base

def issue_du_refus(refus, id_societe, nature, debut, fin):
    """Documentation retirée de la version publique."""
    libelle, endpoint = ISSUES_REFUS[refus.type]
    if endpoint == 'voir':
        lien = _url_voir(id_societe, nature, debut, fin)
    elif endpoint == 'registre':
        lien = _lien_issue({'endpoint': 'comptabilite.declarations_deposees_vue', 'params': {'id_societe': id_societe}})
    else:
        lien = ''
    return {'libelle': libelle, 'lien': lien}

@bp.before_request
def garde_carte_interne():
    """Documentation retirée de la version publique."""
    if PARAMETRE_CARTE not in request.args and PARAMETRE_CARTE not in request.form:
        return None
    cle = request.view_args or {}
    if all(k in cle for k in ('id_societe', 'nature', 'periode_debut', 'periode_fin')):
        _cle(cle['id_societe'], cle['nature'], cle['periode_debut'], cle['periode_fin'])
    restants = [(nom, valeur) for nom, valeur in request.args.items(multi=True) if nom != PARAMETRE_CARTE]
    adresse = quote(request.path, safe='/') + ('?' + urlencode(restants) if restants else '')
    phrase = PHRASE_CARTE if request.method == 'POST' else PHRASE_PLEINE_PAGE
    if request.method == 'POST' and 'id_societe' in cle:
        adresse = _url_voir(cle['id_societe'], cle['nature'], cle['periode_debut'], cle['periode_fin'])
    return make_response(render_template('controle_liasse_carte.html', phrase=phrase, adresse=adresse, lien=LIEN_PLEINE_PAGE), 200)

def texte_refus(refus, id_societe='', preuve=None):
    """Documentation retirée de la version publique."""
    if refus.type != 'plancher':
        raise ValueError(f"refus sans texte dans ce sous-lot : {refus.type!r}")
    plancher, fin = refus.params['plancher'], refus.params['fin']
    message = (f"Le logiciel ne contient pas de données avant le {plancher} : la liasse d'une période qui finit le "
               f"{_date_fr(fin)} ne peut pas être contrôlée dans cette base.")
    if preuve is None:
        preuve = base_de_preuve_courante()
    if not preuve:
        return TexteRefus(message, CONSIGNE_BASE_DE_PREUVE, AIDE_BASE_DE_PREUVE)
    lien = _lien_issue({'endpoint': 'comptabilite.declarations_deposees_vue', 'params': {'id_societe': id_societe}})
    return TexteRefus(message, '', '', f"Choisir une période à partir du {plancher}", lien)

@dataclass(frozen=True)
class BlocRegistre:
    """Documentation retirée de la version publique."""
    natures: tuple = ()
    controlables: tuple = ()
    nb_sous_plancher: int = 0
    groupe: str = ''
    refus: object = None
    illisible: bool = False
    phrase_illisible: str = ''

def _phrase_groupe(nombre, plancher):
    """Documentation retirée de la version publique."""
    if nombre == 1:
        return f"1 période antérieure au {plancher} : elle ne se contrôle pas dans cette base."
    return f"{nombre} périodes antérieures au {plancher} : elles ne se contrôlent pas dans cette base."

def bloc_du_registre(propositions):
    """Documentation retirée de la version publique."""
    natures = tuple(cl.NATURES_CONTROLEES)
    candidates = [p for p in (propositions or ()) if p.get('nature') in natures]
    if not candidates:
        return BlocRegistre(natures)
    try:
        texte = groupe = None
        with get_db_context() as conn:
            jugees = [(p, refus_plancher(conn, p['fin'])) for p in candidates]
            refuses = [refus for _, refus in jugees if refus is not None]
            if refuses:
                ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND (id_societe IS NULL OR id_societe = '')",
                                     (PARAM_NATURE_BASE,)).fetchone()
                preuve = ligne is not None and (ligne[0] or '').strip() == NATURE_BASE_PREUVE_2025
                texte = texte_refus(refuses[0], preuve=preuve)
        controlables = tuple(p for p, refus in jugees if refus is None)
        if refuses:
            groupe = _phrase_groupe(len(refuses), refuses[0].params['plancher'])
            if texte.lien and texte.lien.split('?')[0] == url_for('comptabilite.declarations_deposees_vue'):
                texte = replace(texte, libelle_lien='', lien='')
        return BlocRegistre(natures, controlables, len(refuses), groupe or '', texte)
    except Exception:
        current_app.logger.exception("controle_liasse : bloc du registre illisible")
        return BlocRegistre(natures, illisible=True, phrase_illisible=PHRASE_REGISTRE_ILLISIBLE)

def _lien_issue(issue):
    """Documentation retirée de la version publique."""
    if not issue or not issue.get('endpoint'):
        return ''
    try:
        return url_for(issue['endpoint'], **dict(issue.get('params') or {}))
    except BuildError:
        return ''

def _entier_fr(n, signe=False):
    corps = f"{abs(n):,}".replace(',', ' ')
    if n < 0:
        return _MOINS + corps
    return ('+' + corps) if signe and n > 0 else corps

def _euros_fr(n):
    return _entier_fr(n) + ' €'

def _ecart_fr(ligne):
    """Documentation retirée de la version publique."""
    ecart = ligne.ecart_centimes
    if ecart is None:
        return '—'
    if ligne.genre == 'nombre':
        return _entier_fr(ecart, signe=True)
    return _centimes_fr(ecart)

def _centimes_fr(ecart):
    """Documentation retirée de la version publique."""
    euros, reste = divmod(abs(ecart), 100)
    signe = _MOINS if ecart < 0 else ('+' if ecart > 0 else '')
    return f"{signe}{euros:,}".replace(',', ' ') + f",{reste:02d} €"

def _decomposition(ligne):
    """Documentation retirée de la version publique."""
    d = ligne.decomposition
    if d is None:
        return None
    valeurs = [d.ecart_total] + ([d.somme_ecarts_lignes, d.reste] if d.somme_ecarts_lignes is not None else [])
    return {'lignes': [(libelle, _centimes_fr(valeur)) for libelle, valeur in zip(LIBELLES_DECOMPOSITION, valeurs)],
            'phrase': code_fr(dire(d.phrase))}

def _nombre_de_nulles(resultat):
    """Documentation retirée de la version publique."""
    return sum(1 for ligne in resultat.lignes if ligne.etat == 'calcul_seul' and ligne.nulle)

def _phrase_nulles(nombre, toutes):
    """Documentation retirée de la version publique."""
    if nombre == 0:
        return "Aucune case calculée seulement, à 0 €."
    if toutes:
        return "1 case calculée seulement, à 0 €, est listée." if nombre == 1 else f"{nombre} cases calculées seulement, à 0 €, sont listées."
    if nombre == 1:
        return "1 case calculée seulement, à 0 €, n'est pas listée : elle s'affiche sous « Toutes les cases »."
    return f"{nombre} cases calculées seulement, à 0 €, ne sont pas listées : elles s'affichent sous « Toutes les cases »."

def _calcule(ligne):
    """Documentation retirée de la version publique."""
    if ligne.calcule_euros is not None:
        return SimpleNamespace(etat='servi', valeur_euros=ligne.calcule_euros, regle='')
    if ligne.raison_code == 'vide':
        return SimpleNamespace(etat='vide', valeur_euros=None, regle='')
    if ligne.raison_code == 'incertain_sans_valeur':
        return SimpleNamespace(etat='incertain', valeur_euros=None, regle='')
    return SimpleNamespace(etat='a_servir', valeur_euros=None, regle='') if ligne.calcule_centimes is None \
        else SimpleNamespace(etat='servi', valeur_euros=ligne.calcule_centimes // 100, regle='')

def _recu(ligne):
    if ligne.recu is None:
        return '—'
    return _entier_fr(ligne.recu) if ligne.genre == 'nombre' else _euros_fr(ligne.recu)

def texte_recu(ligne):
    """Documentation retirée de la version publique."""
    return _recu(ligne)

def _tableaux(controle, toutes=True):
    """Documentation retirée de la version publique."""
    liasse, resultat = controle.liasse, controle.resultat
    noms = dict(liasse.noms_de_portee)
    etiquettes = {f: dict(lot) for f, lot in liasse.portees.items()}
    tableaux = {}
    for ligne in resultat.lignes:
        if not toutes and ligne.etat == 'calcul_seul' and ligne.nulle:
            continue
        cle = (ligne.formulaire, ligne.portee)
        if cle not in tableaux:
            titre = ligne.formulaire
            nom = noms.get(ligne.formulaire, '')
            if ligne.portee:
                titre += f" — {nom} {etiquettes.get(ligne.formulaire, {}).get(ligne.portee, ligne.portee)}".replace('  ', ' ')
            absent = bool(ligne.portee) and not liasse.motif and ligne.portee not in etiquettes.get(ligne.formulaire, {})
            tableaux[cle] = {'titre': titre, 'absent': absent, 'lignes': []}
        tableaux[cle]['lignes'].append({
            'case': ligne.code_recu or ligne.case, 'case_affichee': code_fr(ligne.code_recu or ligne.case), 'libelle': ligne.libelle,
            'recu': _recu(ligne), 'calcule': _calcule(ligne), 'ecart': _ecart_fr(ligne), 'ligne': ligne,
            'etat_texte': texte_etat(ligne), 'decomposition': _decomposition(ligne),
            'classe': CLASSES_ETAT.get(ligne.etat, 'bg-secondary')})
    return list(tableaux.values())

def _pastilles(resultat):
    return [{'etat': etat, 'libelle': LIBELLES_ETATS[etat], 'nombre': n, 'classe': CLASSES_ETAT[etat]}
            for etat, n in resultat.decompte.items() if n]

def _est_civile(debut, fin):
    return debut[:4] == fin[:4] and debut[4:] == '-01-01' and fin[4:] == '-12-31'

def _cle(id_societe, nature, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    societe = entites.get_societe(id_societe)
    if not societe or societe.get('archive'):
        abort(404)
    if nature not in cl.NATURES_CONTROLEES:
        abort(404)
    for texte in (periode_debut, periode_fin):
        if not _RE_DATE.fullmatch(texte):
            abort(404)
        try:
            date.fromisoformat(texte)
        except ValueError:
            abort(404)
    if periode_debut > periode_fin:
        abort(404)
    return societe

@bp.route('/<id_societe>/<nature>/<periode_debut>/<periode_fin>', methods=['GET'])
def voir(id_societe, nature, periode_debut, periode_fin, refus_creation='', presentation_choisie='', refus_annulation='',
         motif_tape='', issue_refus=None):
    """Documentation retirée de la version publique."""
    societe = _cle(id_societe, nature, periode_debut, periode_fin)
    page = {'societe': societe, 'nature': nature, 'debut': _date_fr(periode_debut), 'fin': _date_fr(periode_fin),
            'civile': _est_civile(periode_debut, periode_fin), 'refus': None, 'echec': '', 'echec_issue': '',
            'controle': None, 'tableaux': (), 'pastilles': (), 'issue_calcul': None, 'presentations': (), 'action_creer': '',
            'refus_creation': refus_creation, 'presentation_choisie': presentation_choisie, 'liens_saisie': (),
            'hors_registre': '', 'garde': None, 'annulation': None, 'refus_annulation': refus_annulation, 'verdict': '', 'tables_absentes': '', 'issue_refus': issue_refus,
            'filtres': (), 'titre_filtre': TITRE_FILTRE, 'phrase_nulles': ''}
    filtre = request.args.get('filtre', FILTRE_A_REGARDER)
    if filtre not in dict(LIBELLES_FILTRE):
        filtre = FILTRE_A_REGARDER
    try:
        with get_db_context() as conn:
            en_vigueur = releve_en_vigueur(conn, id_societe, nature, periode_debut, periode_fin)
            if en_vigueur is not None:
                page['annulation'] = {
                    'action': _url_voir(id_societe, nature, periode_debut, periode_fin) + '/annuler', 'titre': TITRE_ANNULER,
                    'champ': CHAMP_MOTIF, 'aide': AIDE_ANNULER, 'bouton': BOUTON_ANNULER,
                    'motif': motif_tape, 'jeton': jeton_etat(conn, en_vigueur['id'])}
            refus = refus_plancher(conn, periode_fin)
            if refus is not None:
                page['refus'] = texte_refus(refus, id_societe)
            else:
                controle = cl.controler(conn, id_societe, nature, periode_debut, periode_fin)
                page['controle'] = controle
                if controle.tables_absentes and not controle.liasse.motif:
                    page['tables_absentes'] = cl.motif_tables_absentes(controle.liasse.millesime, periode_debut, periode_fin)
                if controle.liasse.issue:
                    page['issue_calcul'] = {'libelle': controle.liasse.issue.get('libelle', ''),
                                            'lien': _lien_issue(controle.liasse.issue)}
                if controle.resultat is not None:
                    page['liens_saisie'] = [(f, _url_saisie(id_societe, nature, periode_debut, periode_fin, f))
                                            for f in controle.liasse.inventaire]
                    toutes = filtre == FILTRE_TOUTES
                    page['tableaux'] = _tableaux(controle, toutes)
                    page['filtres'] = [(code, libelle, _url_voir(id_societe, nature, periode_debut, periode_fin)
                                        + ('' if code == FILTRE_A_REGARDER else f"?filtre={code}"), code == filtre)
                                       for code, libelle in LIBELLES_FILTRE]
                    page['phrase_nulles'] = _phrase_nulles(_nombre_de_nulles(controle.resultat), toutes)
                    page['pastilles'] = _pastilles(controle.resultat)
                    page['verdict'] = dire(controle.resultat.verdict)
                elif _periode_au_registre(conn, id_societe, nature, periode_debut, periode_fin):
                    garde = refus_regime_creation(societe, nature)
                    if garde:
                        page['garde'] = {'texte': garde, 'libelle': a72.ISSUE_FICHE['libelle'],
                                         'lien': _lien_issue({**a72.ISSUE_FICHE, 'params': {'id_societe': id_societe}})}
                    else:
                        page['presentations'] = [(p, TITRES_PRESENTATION.get(p, p)) for p in
                                                 presentations_disponibles(nature, controle.liasse.millesime)]
                        page['action_creer'] = url_for('controle_liasse.voir', id_societe=id_societe, nature=nature,
                                                       periode_debut=periode_debut, periode_fin=periode_fin) + '/creer'
                elif not refus_creation:
                    page['hors_registre'] = PHRASE_HORS_REGISTRE
    except EXCEPTIONS_DU_CONTROLE as exc:
        current_app.logger.warning("controle_liasse : contrôle impossible (%s)", type(exc).__name__)
        page['controle'] = None
        page['tableaux'], page['pastilles'], page['presentations'], page['filtres'], page['phrase_nulles'] = (), (), (), (), ''
        if isinstance(exc, ErreurCorrespondance):
            page['echec'] = PHRASE_CORRESPONDANCE
            if str(exc).startswith(DEBUT_CORRESPONDANCE_ABSENTE):
                page['echec_issue'] = ISSUE_CORRESPONDANCE_ABSENTE
        else:
            page['echec'] = PHRASE_ECHEC
    return render_template('controle_liasse.html', page=page, absent_du_calcul=ABSENT_DU_CALCUL)

PREFIXE_CHAMP = 'v|'
PHRASE_HORS_REGISTRE = ("Cette période ne figure pas au registre des déclarations de la société : un relevé se commence depuis "
                        "une déclaration du registre.")
PHRASE_SANS_RELEVE = "Aucun relevé n'est saisi pour cette période : commencez-le depuis la page de contrôle."
PHRASE_PORTEE_A_CHOISIR = "Choisissez d'abord ce que vous saisissez :"
PHRASE_CALCUL_INCONNU = ("Le calcul est refusé : la liste des portées du calcul est inconnue ; seules les portées déjà présentes "
                         "dans le relevé sont offertes.")
AIDE_SAISIE = ("Tapez les montants en euros entiers, tels qu'ils sont imprimés. Laissez vide une case vide sur la pièce : vide ne "
               "veut pas dire zéro.")
AIDE_LIGNE_LIBRE = ('Une case imprimée sur votre pièce et absente de cette grille ? Recopiez son code, son libellé et son montant : '
                    'elle sera montrée "non rapprochée", jamais ignorée.')
MENTION_LIGNE_NEUVE = "Ligne tapée dans cet onglet, pas encore enregistrée."
TITRE_ANNULER = "Annuler ce relevé"
CHAMP_MOTIF = "Motif de l'annulation (obligatoire)"
BOUTON_ANNULER = "Annuler ce relevé"
GARDE_REGIME_VIDE = "Aucun relevé de liasse ne peut être créé tant que le régime fiscal de cette société n'est pas renseigné."
GARDE_REGIME_INCONNU = "Le régime fiscal de cette société n'est pas reconnu : aucun relevé de liasse ne peut être créé."
GARDE_SANS_2072 = "Une personne physique ou une indivision ne dépose pas de déclaration 2072 : aucun relevé de liasse ne peut être créé."
AIDE_ANNULER = "Le relevé et ses cases restent consultables ; la déclaration pourra être saisie de nouveau."
PHRASE_MOTIF_REQUIS = "Dites pourquoi vous annulez ce relevé : le motif est obligatoire. Rien n'a été modifié."
PHRASE_PAGE_PERIMEE = ("Le relevé a changé depuis l'affichage de cette page : vérifiez-le ci-dessus, puis confirmez l'annulation. "
                       "Rien n'a été modifié.")
REPERE_DU_LOGICIEL = 'repère du logiciel'
TITRE_PORTEE = 'Portée :'

def _url_saisie(id_societe, nature, periode_debut, periode_fin, formulaire, portee=''):
    parametres = {'portee': portee} if portee else {}
    return url_for('controle_liasse.saisie', id_societe=id_societe, nature=nature, periode_debut=periode_debut,
                   periode_fin=periode_fin, formulaire=formulaire, **parametres)

def _url_voir(id_societe, nature, periode_debut, periode_fin):
    return url_for('controle_liasse.voir', id_societe=id_societe, nature=nature, periode_debut=periode_debut,
                   periode_fin=periode_fin)

def _etat_au_registre(conn, id_societe, nature, debut, fin):
    """Documentation retirée de la version publique."""
    from routes.comptabilite import _aujourdhui_declarations
    if any((d['nature'], d['periode_debut'], d['periode_fin']) == (nature, debut, fin) for d in dd.lister(conn, id_societe)):
        return 'depose'
    if any((p['nature'], p['debut'], p['fin']) == (nature, debut, fin)
           for p in dd.periodes_proposees(conn, id_societe, _aujourdhui_declarations())):
        return 'propose'
    return ''

def refus_regime_creation(societe, nature):
    """Documentation retirée de la version publique."""
    regime = regime_effectif(societe)
    if not regime:
        return GARDE_REGIME_VIDE
    if fd._famille(regime) is None:
        return GARDE_REGIME_INCONNU
    if nature == '2072' and nature_fiscale_entite((societe or {}).get('forme_juridique')) in NATURES_SANS_2072:
        return GARDE_SANS_2072
    return ''

def _periode_au_registre(conn, id_societe, nature, debut, fin):
    """Documentation retirée de la version publique."""
    return bool(_etat_au_registre(conn, id_societe, nature, debut, fin))

@bp.route('/<id_societe>/<nature>/<periode_debut>/<periode_fin>/creer', methods=['POST'])
def creer(id_societe, nature, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    societe = _cle(id_societe, nature, periode_debut, periode_fin)
    presentation = request.form.get('presentation', '')
    message, statut, issue = '', 0, None
    with get_db_context(commit=True) as conn:
        etat = _etat_au_registre(conn, id_societe, nature, periode_debut, periode_fin)
        if not etat:
            message, statut = PHRASE_HORS_REGISTRE, 422
        elif refus_regime_creation(societe, nature):
            statut = 422
        else:
            try:
                creer_releve(conn, id_societe, nature, periode_debut, periode_fin, presentation, variante='initiale')
            except RefusReleve as exc:
                statut = exc.statut
                message = '' if exc.type == 'plancher' else dire(exc.message)
                issue = issue_du_refus(exc, id_societe, nature, periode_debut, periode_fin)
    if not statut:
        origine = 'la déclaration enregistrée' if etat == 'depose' else 'la déclaration du registre'
        flash(f"Relevé commencé : {origine} porte sur {nature}, du {_date_fr(periode_debut)} au "
              f"{_date_fr(periode_fin)}. Saisissez ses cases ci-dessous.", 'success')
        return redirect(_url_voir(id_societe, nature, periode_debut, periode_fin))
    corps = voir(id_societe, nature, periode_debut, periode_fin, refus_creation=message, presentation_choisie=presentation,
                 issue_refus=issue if message else None)
    return make_response(corps, statut)

def _preparer_saisie(conn, id_societe, nature, debut, fin, formulaire):
    """Documentation retirée de la version publique."""
    releve = releve_en_vigueur(conn, id_societe, nature, debut, fin)
    if releve is None:
        return None
    liasse = cl.liasse_calculee(conn, id_societe, nature, debut, fin)
    if formulaire not in liasse.inventaire:
        abort(404)
    correspondance = charger_correspondance(nature, releve['presentation'], liasse.millesime, liasse.inventaire)
    cases = [c for c in cases_en_vigueur(conn, releve['id']) if c['formulaire'] == formulaire]
    portees = None
    if formulaire in dict(liasse.noms_de_portee):
        portees = dict(liasse.portees.get(formulaire, ()))
        for case in cases:
            portees.setdefault(case['portee'], case['portee'])
    return SimpleNamespace(releve=releve, liasse=liasse, correspondance=correspondance, cases=cases, portees=portees)

def _mention(tapes, cle, valeur):
    """Documentation retirée de la version publique."""
    if tapes is None or cle not in tapes or tapes[cle].strip() == valeur:
        return ''
    return f"Vous aviez tapé {tapes[cle].strip()}." if tapes[cle].strip() else "Vous aviez laissé cette case vide."

def _lignes_de_grille(prep, formulaire, portee, saisis, tapes=None):
    """Documentation retirée de la version publique."""
    en_vigueur = {(c['code_recu'], c['colonne']): c for c in prep.cases if c['portee'] == portee}
    cabinet = prep.releve['presentation'] == 'cabinet'
    grille, vues = [], set()
    for code, colonne, genre, libelle, case in prep.correspondance.codes_de_saisie(formulaire):
        vues.add((code, colonne))
        reserve = getattr(prep.correspondance.rapprocher(formulaire, code, colonne), 'reserve', '')
        if saisis is not None and (code, colonne) in saisis:
            valeur = saisis[(code, colonne)]
        else:
            valeur = str(en_vigueur[(code, colonne)]['valeur']) if (code, colonne) in en_vigueur else ''
        grille.append({'nom': f"{PREFIXE_CHAMP}{code}|{colonne}", 'code': code, 'code_affiche': code_fr(code), 'colonne': colonne,
                       'libelle': libelle,
                       'repere': REPERE_DU_LOGICIEL in reserve, 'reserve': reserve, 'genre': genre, 'valeur': valeur,
                       'mention': _mention(tapes, (code, colonne), valeur),
                       'rappel': (f"ligne {code_fr(code)} du cabinet = ligne {code_fr(case)} du formulaire officiel"
                                  if cabinet and case and case != code else '')})
    libres = []
    for (code, colonne), c in sorted(en_vigueur.items()):
        if (code, colonne) in vues:
            continue
        valeur = saisis[(code, colonne)] if saisis is not None and (code, colonne) in saisis else str(c['valeur'])
        libres.append({'nom': f"{PREFIXE_CHAMP}{code}|{colonne}", 'code': code, 'code_affiche': code_fr(code), 'colonne': colonne,
                       'libelle': c['libelle_lu'],
                       'valeur': valeur, 'mention': _mention(tapes, (code, colonne), valeur)})
    return grille, libres

def _rendre_saisie(conn, id_societe, nature, debut, fin, formulaire, portee, saisis=None, nouvelle=None, refus=None, statut=200):
    """Documentation retirée de la version publique."""
    tapes = None
    if refus is not None and refus.type in ('perime', 'course'):
        tapes, saisis = saisis, None
    societe = _cle(id_societe, nature, debut, fin)
    page = {'societe': societe, 'nature': nature, 'debut': _date_fr(debut), 'fin': _date_fr(fin), 'formulaire': formulaire,
            'echec': '', 'refus': dire(refus.message) if refus else '',
            'issue_refus': issue_du_refus(refus, id_societe, nature, debut, fin) if refus else None, 'portee': portee, 'choix_portee': (), 'grille': (),
            'libres': (), 'tapes': (), 'jeton': 0, 'aide': AIDE_SAISIE, 'note_colonne': cl.NOTE_COLONNE_NETTE_2065 if nature == '2065' else '', 'aide_libre': AIDE_LIGNE_LIBRE, 'calcul_inconnu': '', 'issue_calcul': None,
            'nouvelle': nouvelle or {'code': '', 'libelle': '', 'montant': ''}, 'portee_absente': '', 'mention_repere': REPERE_DU_LOGICIEL,
            'titre_portee': PHRASE_PORTEE_A_CHOISIR if not portee else TITRE_PORTEE,
            'mention_neuve': MENTION_LIGNE_NEUVE if tapes is not None and any(v.strip() for v in (nouvelle or {}).values()) else '',
            'retour': _url_voir(id_societe, nature, debut, fin), 'action': _url_saisie(id_societe, nature, debut, fin, formulaire)}
    try:
        prep = _preparer_saisie(conn, id_societe, nature, debut, fin, formulaire)
    except EXCEPTIONS_DU_CONTROLE as exc:
        current_app.logger.warning("controle_liasse : grille impossible (%s)", type(exc).__name__)
        page['echec'] = PHRASE_CORRESPONDANCE if isinstance(exc, ErreurCorrespondance) else PHRASE_ECHEC
        page['tapes'] = [f"{code}{'' if colonne == 'N' else ' (' + colonne + ')'} : {valeur.strip()}"
                         for (code, colonne), valeur in (saisis or {}).items() if valeur.strip()]
        if nouvelle and nouvelle['montant'].strip():
            page['tapes'].append(f"{nouvelle['code']} {nouvelle['libelle']} : {nouvelle['montant'].strip()}".replace('  ', ' '))
        return make_response(render_template('controle_liasse_saisie.html', page=page), statut)
    if prep is None:
        flash(PHRASE_SANS_RELEVE, 'warning')
        return redirect(page['retour'])
    if prep.liasse.motif:
        page['calcul_inconnu'] = PHRASE_CALCUL_INCONNU
        page['issue_calcul'] = {'libelle': (prep.liasse.issue or {}).get('libelle', ''), 'lien': _lien_issue(prep.liasse.issue)}
    page['jeton'] = jeton_etat(conn, prep.releve['id'])
    if prep.portees is None:
        page['portee'] = portee = ''
    else:
        calculees = dict(prep.liasse.portees.get(formulaire, ()))
        page['choix_portee'] = [(code, libelle, _url_saisie(id_societe, nature, debut, fin, formulaire, code),
                                 code not in calculees and not prep.liasse.motif) for code, libelle in prep.portees.items()]
        if portee not in prep.portees:
            if portee and refus is None:
                abort(404)
            page['portee_absente'] = PHRASE_PORTEE_A_CHOISIR
            return make_response(render_template('controle_liasse_saisie.html', page=page, absent_du_calcul=ABSENT_DU_CALCUL), statut)
    page['grille'], page['libres'] = _lignes_de_grille(prep, formulaire, portee, saisis, tapes)
    return make_response(render_template('controle_liasse_saisie.html', page=page, absent_du_calcul=ABSENT_DU_CALCUL), statut)

@bp.route('/<id_societe>/<nature>/<periode_debut>/<periode_fin>/saisie/<formulaire>', methods=['GET'])
def saisie(id_societe, nature, periode_debut, periode_fin, formulaire):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        return _rendre_saisie(conn, id_societe, nature, periode_debut, periode_fin, formulaire, request.args.get('portee', ''))

@bp.route('/<id_societe>/<nature>/<periode_debut>/<periode_fin>/saisie/<formulaire>', methods=['POST'])
def enregistrer(id_societe, nature, periode_debut, periode_fin, formulaire):
    """Documentation retirée de la version publique."""
    _cle(id_societe, nature, periode_debut, periode_fin)
    portee = request.form.get('portee', '')
    saisis = {}
    for nom in request.form:
        if nom.startswith(PREFIXE_CHAMP):
            code, _, colonne = nom[len(PREFIXE_CHAMP):].rpartition('|')
            saisis[(code, colonne)] = request.form.get(nom, '')
    nouvelle = {'code': request.form.get('nl_code', ''), 'libelle': request.form.get('nl_libelle', ''),
                'montant': request.form.get('nl_montant', '')}
    try:
        jeton = int(request.form.get('jeton', '').strip())
    except ValueError:
        jeton = -1
    libres = ((nouvelle['code'], nouvelle['libelle'], 'N', nouvelle['montant']),)
    with get_db_context(commit=True) as conn:
        try:
            prep = _preparer_saisie(conn, id_societe, nature, periode_debut, periode_fin, formulaire)
        except EXCEPTIONS_DU_CONTROLE as exc:
            current_app.logger.warning("controle_liasse : enregistrement impossible (%s)", type(exc).__name__)
            return _rendre_saisie(conn, id_societe, nature, periode_debut, periode_fin, formulaire, portee, saisis, nouvelle,
                                  statut=422)
        if prep is None:
            flash(PHRASE_SANS_RELEVE, 'warning')
            return redirect(_url_voir(id_societe, nature, periode_debut, periode_fin))
        grille = {(code, colonne): genre for code, colonne, genre, _, _ in prep.correspondance.codes_de_saisie(formulaire)}
        try:
            bilan = enregistrer_cases(conn, prep.releve['id'], formulaire, portee, saisis, grille, jeton, libres,
                                      None if prep.portees is None else set(prep.portees))
        except RefusReleve as exc:
            return _rendre_saisie(conn, id_societe, nature, periode_debut, periode_fin, formulaire, portee, saisis, nouvelle,
                                  exc, exc.statut)
    flash(f"{bilan.crees} cases enregistrées, {bilan.corrigees} corrigées, {bilan.retirees} retirées.", 'success')
    return redirect(_url_voir(id_societe, nature, periode_debut, periode_fin))

@bp.route('/<id_societe>/<nature>/<periode_debut>/<periode_fin>/annuler', methods=['POST'])
def annuler(id_societe, nature, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    _cle(id_societe, nature, periode_debut, periode_fin)
    motif = request.form.get('motif', '')
    try:
        jeton = int(request.form.get('jeton', '').strip())
    except ValueError:
        jeton = -1
    message, statut, issue = '', 0, None
    with get_db_context(commit=True) as conn:
        releve = releve_en_vigueur(conn, id_societe, nature, periode_debut, periode_fin)
        if releve is None:
            message, statut = PHRASE_SANS_RELEVE, 422
        elif jeton != jeton_etat(conn, releve['id']):
            message, statut = PHRASE_PAGE_PERIMEE, 422
        elif not motif.strip():
            message, statut = PHRASE_MOTIF_REQUIS, 422
        else:
            etat = _etat_au_registre(conn, id_societe, nature, periode_debut, periode_fin)
            try:
                annuler_releve(conn, releve['id'], motif)
            except RefusReleve as exc:
                message, statut = dire(exc.message), exc.statut
                issue = issue_du_refus(exc, id_societe, nature, periode_debut, periode_fin)
    if not statut:
        origine = 'la déclaration enregistrée' if etat == 'depose' else 'la déclaration du registre'
        flash(f"Relevé annulé : {origine} porte sur {nature}, du {_date_fr(periode_debut)} au {_date_fr(periode_fin)}. "
              f"Vous pouvez le recommencer.", 'success')
        return redirect(_url_voir(id_societe, nature, periode_debut, periode_fin))
    corps = voir(id_societe, nature, periode_debut, periode_fin, refus_annulation=message, motif_tape=motif, issue_refus=issue)
    return make_response(corps, statut)
