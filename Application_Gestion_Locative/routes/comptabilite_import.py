"""Documentation retirée de la version publique."""
import calendar
import hashlib
import os
import re
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

import navigation
from db import avis_taxe_fonciere as atf
from db import balance_importee as bi
from db import cloture_donnees as cd
from db import faits_cloture as fc
from db import methode_taxe_fonciere as mtf
from db.core import get_db_context
from db.fiscal_preparation import regime_effectif
from modules import module_actif
from services import cloture as cl
from services import import_balance as ib
from services import taxe_fonciere as tf
from services.import_balance import ImportBalanceInvalide
from services.refus_metier import message_pour_utilisateur

bp = Blueprint('comptabilite_import', __name__, url_prefix='/comptabilite')

NB_LIGNES_SAISIE = 12
AUTRES_LIGNES = 5
DUREE_ATTENTE_SECONDES = 2 * 3600

def _dossier_attente(creer=False):
    """Documentation retirée de la version publique."""
    dossier = Path(tempfile.gettempdir()) / 'gestion_locative_import_balance'
    if creer:
        dossier.mkdir(parents=True, exist_ok=True)
    return dossier

def _purger(dossier):
    """Documentation retirée de la version publique."""
    if not dossier.is_dir():
        return
    limite = time.time() - DUREE_ATTENTE_SECONDES
    for chemin in dossier.glob('*.bin'):
        try:
            if chemin.stat().st_mtime < limite:
                chemin.unlink()
        except OSError:
            continue
    _retirer_si_vide(dossier)

def _retirer_si_vide(dossier):
    try:
        dossier.rmdir()
    except OSError:
        pass

def _oublier(dossier, octets):
    """Documentation retirée de la version publique."""
    try:
        (dossier / (hashlib.sha256(octets).hexdigest() + '.bin')).unlink()
    except OSError:
        pass
    _retirer_si_vide(dossier)

def _nom_fichier(fichier):
    nom = Path((fichier.filename or '').replace('\\', '/')).name
    return re.sub(r'[\x00-\x1f]', '', nom)[:120]

def _societes(conn):
    return [dict(r) for r in conn.execute(
        "SELECT id_societe, nom_societe FROM societes WHERE COALESCE(archive, 0) = 0 ORDER BY nom_societe").fetchall()]

def _exercices(conn, id_societe):
    if not id_societe:
        return []
    return [dict(r) for r in conn.execute(
        "SELECT id_exercice, date_debut, date_fin, statut FROM exercices_comptables WHERE id_societe = ? "
        "AND COALESCE(archive, 0) = 0 ORDER BY date_debut DESC", (id_societe,)).fetchall()]

def _champs(source):
    return {'id_societe': (source.get('id_societe') or '').strip(), 'id_exercice': (source.get('id_exercice') or '').strip(),
            'nature': (source.get('nature') or 'cloture').strip()}

def _rendre_import(erreur=None, status=200, information=None):
    champs = _champs(request.form if request.method == 'POST' else request.args)
    with get_db_context() as conn:
        return render_template('comptabilite_import_balance.html', societes=_societes(conn),
                               exercices=_exercices(conn, champs['id_societe']), champs=champs, erreur=erreur,
                               information=information, taille_max_mo=ib.TAILLE_MAX_FICHIER // (1024 * 1024)), status

@bp.route('/import-balance', methods=['GET', 'POST'])
def import_balance():
    dossier = _dossier_attente()
    _purger(dossier)
    if request.method == 'GET':
        return _rendre_import()
    champs = _champs(request.form)
    etape = request.form.get('etape', 'apercu')
    fichier = request.files.get('fichier')
    octets = fichier.read(ib.TAILLE_MAX_FICHIER + 1) if fichier and fichier.filename else b''
    nom = _nom_fichier(fichier) if octets else (request.form.get('nom_fichier') or '')[:120]
    if etape == 'enregistrer' and not octets:
        jeton = request.form.get('jeton', '')
        chemin = dossier / (jeton + '.bin') if re.fullmatch(r'[0-9a-f]{64}', jeton) else None

        if chemin is not None:
            racine = os.path.realpath(dossier)
            cible = os.path.realpath(chemin)
            if cible.startswith(racine + os.sep):
                chemin = Path(cible)
            else:
                chemin = None
        if chemin is None or not chemin.is_file():
            if chemin is not None:
                with get_db_context() as conn:
                    deja = bi.balance_deja_enregistree(conn, champs['id_societe'], champs['id_exercice'], champs['nature'], jeton)
                    message_deja = (bi.message_deja_enregistree(conn, champs['id_societe'], champs['id_exercice'],
                                                                champs['nature'], deja) if deja else None)
                if deja:
                    return _rendre_import(status=422, information=message_deja)
            return _rendre_import("L'aperçu a expiré : choisissez de nouveau le fichier pour le vérifier.", 422)
        octets = chemin.read_bytes()
        if hashlib.sha256(octets).hexdigest() != jeton:
            return _rendre_import("Le fichier gardé pour l'aperçu est altéré : choisissez-le de nouveau.", 422)
    if not octets:
        return _rendre_import("Choisissez un fichier à importer.", 422)
    try:
        with get_db_context(commit=True) as conn:
            if etape == 'enregistrer':
                id_balance = bi.importer_fichier(conn, champs['id_societe'], champs['id_exercice'], champs['nature'],
                                                 nom, octets)
            else:
                apercu = bi.analyser_fichier(conn, champs['id_societe'], champs['id_exercice'], champs['nature'], nom, octets)
    except ImportBalanceInvalide as refus:
        return _rendre_import(message_pour_utilisateur(refus), 422)
    if etape == 'enregistrer':
        _oublier(dossier, octets)
        flash("Balance enregistrée. Elle fait désormais foi pour cet exercice ; les versions précédentes restent dans l'historique.",
              'success')
        return redirect(url_for('comptabilite_import.balances_liste', id_societe=champs['id_societe']))
    if apercu.controle.equilibre and not apercu.doublon:
        _dossier_attente(creer=True)
        (dossier / (apercu.empreinte + '.bin')).write_bytes(octets)
    return render_template('comptabilite_import_apercu.html', apercu=apercu, champs=champs, nom_fichier=nom,
                           lignes_affichees=apercu.lignes[:30], euros=ib.euros, date_fr=ib.date_fr)

def _lignes_saisies(form):
    comptes, libelles = form.getlist('compte'), form.getlist('libelle')
    debits, credits = form.getlist('debit'), form.getlist('credit')
    n = max(len(comptes), len(libelles), len(debits), len(credits))

    def case(liste, i):
        return liste[i] if i < len(liste) else ''
    return [(case(comptes, i), case(libelles, i), case(debits, i), case(credits, i)) for i in range(n)]

def _rendre_saisie(erreur=None, status=200, lignes=None):
    champs = _champs(request.form if request.method == 'POST' else request.args)
    lignes = list(lignes or [])
    lignes += [('', '', '', '')] * max(NB_LIGNES_SAISIE - len(lignes), AUTRES_LIGNES if lignes else 0)
    with get_db_context() as conn:
        return render_template('comptabilite_saisie_balance.html', societes=_societes(conn),
                               exercices=_exercices(conn, champs['id_societe']), champs=champs, erreur=erreur,
                               lignes=lignes), status

@bp.route('/saisie-balance', methods=['GET', 'POST'])
def saisie_balance():
    if request.method == 'GET':
        return _rendre_saisie()
    champs = _champs(request.form)
    lignes = _lignes_saisies(request.form)
    try:
        with get_db_context(commit=True) as conn:
            apercu = bi.analyser_saisie(conn, champs['id_societe'], champs['id_exercice'], champs['nature'], lignes)
            bi.enregistrer_apercu(conn, apercu)
    except ImportBalanceInvalide as refus:
        return _rendre_saisie(message_pour_utilisateur(refus), 422, lignes)
    for avertissement in apercu.avertissements:
        flash(avertissement, 'warning')
    flash("Balance saisie enregistrée. Elle fait désormais foi pour cet exercice.", 'success')
    return redirect(url_for('comptabilite_import.balances_liste', id_societe=champs['id_societe']))

def _rendre_liste(erreur=None, status=200, releve=None):
    id_societe = (request.values.get('id_societe') or '').strip()
    if not releve:
        releve = {'compte': (request.args.get('releve_compte') or '').strip(),
                  'date_solde': (request.args.get('releve_date') or '').strip()}
        releve = {k: v for k, v in releve.items() if v}
    with get_db_context() as conn:
        synthese = bi.synthese_exercices(conn, id_societe or None)
        return render_template('comptabilite_balances.html', societes=_societes(conn), id_societe=id_societe,
                               synthese=synthese, releves=bi.liste_releves(conn, id_societe or None),
                               erreur=erreur, releve=releve or {}, euros=ib.euros, date_fr=ib.date_fr), status

@bp.route('/balances', methods=['GET'])
def balances_liste():
    return _rendre_liste()

@bp.route('/releves-soldes', methods=['POST'])
def releve_solde_saisie():
    f = request.form
    releve = {k: (f.get(k) or '').strip() for k in ('id_societe', 'compte', 'date_solde', 'solde', 'reference')}
    releve['remplacer'] = f.get('remplacer') == '1'
    try:
        with get_db_context(commit=True) as conn:
            bi.saisir_releve_solde(conn, releve['id_societe'], releve['compte'], releve['date_solde'], releve['solde'],
                                   releve['reference'], remplacer=releve['remplacer'])
    except ImportBalanceInvalide as refus:
        return _rendre_liste(message_pour_utilisateur(refus), 422, releve)
    flash("Solde de relevé enregistré.", 'success')
    return redirect(url_for('comptabilite_import.balances_liste', id_societe=releve['id_societe']))

def _suffixe(rang):
    """Documentation retirée de la version publique."""
    return '' if rang == 0 else str(rang + 1)

def _affectation_demandee(args, personne_physique=False):
    """Documentation retirée de la version publique."""
    nature = (args.get('aff_nature') or '').strip()
    lignes = [((args.get('aff_compte' + _suffixe(r)) or '').strip(), (args.get('aff_montant' + _suffixe(r)) or '').strip())
              for r in range(ib.NB_AFFECTATIONS_MAX)]
    if not (nature or any(c or m for c, m in lignes)):
        return None, ''
    affectations = []
    for rang, (compte, brut) in enumerate(lignes):
        if rang >= 1 and not (compte or brut):
            continue
        from helpers import avec_raison, centimes_saisis_ou_none
        montant = centimes_saisis_ou_none(brut)
        if nature not in ('perte', 'benefice') or not compte or montant is None or montant < 0:
            return None, avec_raison("Affectation illisible : choisissez perte ou bénéfice, un montant positif (par exemple 1 234,56) "
                          "et le compte de destination (%s)." % ib.texte_destinations(personne_physique), brut)
        affectations.append(ib.Affectation(compte=compte, montant_centimes=montant, nature=nature))
    return affectations, ''

def _preselection_affectation(resultat, personne_physique):
    """Documentation retirée de la version publique."""
    if not resultat:
        return {}
    compte = '101000' if personne_physique else ('119000' if resultat > 0 else '110000')
    centimes = abs(resultat)
    return {'aff_nature': 'perte' if resultat > 0 else 'benefice', 'aff_compte': compte,
            'aff_montant': '%d,%02d' % divmod(centimes, 100)}

@bp.route('/balances/<int:id_balance>', methods=['GET'])
def balance_detail(id_balance):
    with get_db_context() as conn:
        entete = bi.balance(conn, id_balance)
        if entete is None:
            abort(404)
        exercice = bi.exercice_par_id(conn, entete['id_exercice'])
        societe = {'nom_societe': bi.nom_societe(conn, entete['id_societe'])}
        personne_physique = bi.est_personne_physique(conn, entete['id_societe'])
        affectation, message_affectation = _affectation_demandee(request.args, personne_physique)
        chaine = banque = suivant = None
        try:
            if entete['nature'] == 'ouverture':
                chaine = bi.controle_chaine(conn, exercice, affectation)
            else:
                banque = bi.controle_banque(conn, exercice)
                suivant = bi.exercice_suivant(conn, exercice)
                if suivant is not None:
                    chaine = bi.controle_chaine(conn, suivant, affectation)
        except ImportBalanceInvalide as refus:
            message_affectation = message_pour_utilisateur(refus)
            chaine = None
        if chaine is not None and chaine[0] in ('premier', 'sans_objet'):
            chaine = None
        ouverture_suivante = (bi.balance_courante(conn, suivant['id_societe'], suivant['id_exercice'], 'ouverture')
                              if suivant else None)

        resultat_n1, preselection = None, {}
        if chaine is not None and chaine[2].get('cloture_precedente'):
            resultat_n1 = ib.resultat_exercice(bi.lignes_de(conn, chaine[2]['cloture_precedente']['id']))
            preselection = _preselection_affectation(resultat_n1, personne_physique)

        formulaire = {**preselection, **dict(request.args.items())}
        return render_template(
            'comptabilite_balance_detail.html', balance=entete, exercice=exercice, societe=societe['nom_societe'],
            lignes=bi.lignes_de(conn, id_balance), versions=bi.historique(conn, entete['id_societe'], entete['id_exercice'],
                                                                         entete['nature']),
            chaine=chaine, banque=banque, ouverture_suivante=ouverture_suivante, resultat_n1=resultat_n1,
            personne_physique=personne_physique, texte_destinations=ib.texte_destinations(personne_physique),
            nb_affectations=ib.NB_AFFECTATIONS_MAX, affectation=formulaire, affectation_demandee=affectation is not None,
            message_affectation=message_affectation,
            euros=ib.euros, date_fr=ib.date_fr)

CHAMPS_AVIS = ('annee', 'id_bien', 'montant', 'date_avis', 'date_reception', 'date_mise_en_recouvrement', 'source')
GESTES_TF = ('avis', 'traitement', 'annuler', 'methode')
_RE_CLOTURE_TF = re.compile(r'[0-9]{2}/[0-9]{2}')

TEXTE_CLOTURE_A_RENSEIGNER = ("Date de clôture à renseigner : la fiche de cette société n'a pas de date de clôture lisible, la taxe foncière ne "
                              "peut pas être répartie entre les exercices.")

def _societes_tf(conn):

    return [dict(r) for r in conn.execute(
        "SELECT * FROM societes WHERE %s ORDER BY nom_societe" % atf.SQL_SOCIETE_ACTIVE).fetchall()]

def _cloture_lisible(texte):
    """Documentation retirée de la version publique."""
    brut = (texte or '').strip()
    if not _RE_CLOTURE_TF.fullmatch(brut):
        return None
    jour, mois = int(brut[:2]), int(brut[3:])
    try:
        date(2000, mois, jour)
    except ValueError:
        return None
    return jour, mois

def _etat_tf(societe):
    """Documentation retirée de la version publique."""
    regime = regime_effectif(societe).upper()
    if not (regime == 'IS' or regime.endswith('-IS')):
        return 'rien'
    cloture = _cloture_lisible(societe.get('date_cloture_exercice'))
    if cloture is None:
        return 'cloture_a_renseigner'
    return 'rien' if cloture == (31, 12) else 'concernee'

def _concernee_tf(societe):
    return _etat_tf(societe) == 'concernee'

def _contexte_tf(conn, valeurs, apres_refus=False):
    """Documentation retirée de la version publique."""
    societes = _societes_tf(conn)
    demandee = (valeurs.get('id_societe') or '').strip()
    societe = next((s for s in societes if s['id_societe'] == demandee), None)
    if societe is None and not demandee and not apres_refus:
        societe = next((s for s in societes if _concernee_tf(s)), None)
    etat = _etat_tf(societe) if societe else ''
    return {'societes': societes, 'societe': societe, 'id_societe': societe['id_societe'] if societe else '',
            'etat': etat, 'concernee': etat == 'concernee'}

def _euros_saisie(centimes):
    return '%d,%02d' % divmod(int(centimes), 100)

def _champs_depuis_avis(ligne):
    return {'annee': str(ligne['annee']), 'id_bien': ligne['id_bien'], 'montant': _euros_saisie(ligne['montant_total_centimes']),
            'date_avis': ligne['date_avis'], 'date_reception': ligne['date_reception'] or '',
            'date_mise_en_recouvrement': ligne['date_mise_en_recouvrement'] or '', 'source': ligne['source']}

def _lien_restaurer_societe():
    """Documentation retirée de la version publique."""
    endpoint = next(e['endpoint'] for e in navigation.catalogue_navigation() if e['id'] == 'archives')
    return url_for(endpoint), 'Restaurer la société (Réglages › Archives)'

def _lien_issue_tf(issue, id_societe, arrete='', en_attente=None):
    """Documentation retirée de la version publique."""
    if not issue:
        return None
    arrete = arrete or None
    genre = issue.get('type')
    if genre == 'corriger':
        return url_for('comptabilite_import.taxe_fonciere', id_societe=id_societe, corrige=issue['id'], arrete=arrete), \
            'Corriger cet avis'
    if genre == 'annuler':
        return url_for('comptabilite_import.taxe_fonciere', id_societe=id_societe, arrete=arrete, **(en_attente or {}),
                       _anchor='ligne-avis-%d' % issue['id']), 'Annuler cet avis'
    if genre == 'ressaisir':
        if en_attente:
            return None
        return url_for('comptabilite_import.taxe_fonciere', id_societe=id_societe, annee=issue['annee'],
                       id_bien=issue['id_bien'] or None, arrete=arrete), 'Saisir de nouveau cet avis'
    if genre == 'societe_archivee':
        return _lien_restaurer_societe()
    if genre == 'societe_cloture':
        return url_for('societes.societes_modifier', id_societe=issue['id']), 'Renseigner la clôture sur la fiche de la société'
    return None

def _fin_conforme(fin, cloture):
    """Documentation retirée de la version publique."""
    jour, mois = cloture
    dernier = calendar.monthrange(fin.year, fin.month)[1]
    if fin.month != mois:
        return False
    return fin.day == jour or (fin.day == dernier and (jour >= dernier or (mois == 2 and jour in (28, 29))))

def _exercice_a_corriger(exercice, cloture):
    """Documentation retirée de la version publique."""
    if cloture is None or (exercice.get('statut') or '').strip().lower() == 'clos':
        return False
    return not _fin_conforme(date.fromisoformat(exercice['date_fin']), cloture)

def _message_a_corriger(exercice, cloture):
    return ("Exercice à corriger : il finit le %s alors que la société clôture le %02d/%02d. Corrigez-le dans « Comptes "
            "et exercices »." % (ib.date_fr(exercice['date_fin']), cloture[0], cloture[1]))

def _blocage_exercice(exercice, exercices, cloture):
    """Documentation retirée de la version publique."""
    if tf.hors_chaine(exercice, exercices):
        return tf.raison_hors_chaine(exercice, exercices)
    if _exercice_a_corriger(exercice, cloture):
        return _message_a_corriger(exercice, cloture)
    return ''

LIBELLE_BASE_TF = {'avis N': "sur l'avis de l'année", 'avis N-1': "sur l'avis de l'année", 'estimee': "estimée sur l'avis de l'année",
                   'fournie': 'montant passé en comptabilité', 'hors_exercice': 'hors de cet exercice', 'a_servir': 'à renseigner',
                   'aucun_bien': "taxe nulle : la société ne détenait aucun bien au 1er janvier"}

def _biens_tf(conn, id_societe):
    """Documentation retirée de la version publique."""
    biens = [dict(r) for r in conn.execute(
        "SELECT id_bien, adresse_complete, COALESCE(archive, 0) AS archive, date_archive, date_acquisition FROM biens "
        "WHERE id_societe = ? ORDER BY id_bien", (id_societe,)).fetchall()]
    for bien in biens:
        sortie = tf.date_de_sortie(bien)
        bien['sortie'] = sortie.isoformat() if sortie else ''
    return biens

def _aujourdhui():
    """Documentation retirée de la version publique."""
    return date.today()

def _methodes_de_page(conn, id_societe, exercices):
    """Documentation retirée de la version publique."""
    return mtf.methodes_des_exercices(conn, id_societe, exercices, _aujourdhui())

def _message_methode(debut, fin):
    """Documentation retirée de la version publique."""
    return "Méthode enregistrée pour l'exercice du %s au %s." % (ib.date_fr(debut), ib.date_fr(fin))

def _douze_mois_exacts(e):
    """Documentation retirée de la version publique."""
    debut, fin = mtf._jour(e['date_debut']), mtf._jour(e['date_fin'])
    try:
        veille_anniversaire = fin.replace(year=fin.year - 1)
    except ValueError:
        veille_anniversaire = fin.replace(year=fin.year - 1, day=28)
    attendu = veille_anniversaire + timedelta(days=1)
    return debut == attendu or ((attendu.month, attendu.day) == (2, 29) and debut == attendu + timedelta(days=1))

def _raccord_chaine(resultats, avis, arrete, biens):
    """Documentation retirée de la version publique."""
    chaine = [({'date_debut': mtf._jour(e['date_debut']), 'date_fin': mtf._jour(e['date_fin'])}, r)
              for e, r, _cause in reversed(resultats)]
    if len(chaine) < 2:
        return None
    for i, (e, _r) in enumerate(chaine):
        if not _douze_mois_exacts(e):
            return None
        if i and e['date_debut'] != chaine[i - 1][0]['date_fin'] + timedelta(days=1):
            return None
    if any(r.statut != 'valeur' for _e, r in chaine):
        return {'a_verifier': True}
    premier, dernier = chaine[0], chaine[-1]
    n1, nk = premier[0]['date_fin'].year, dernier[0]['date_fin'].year
    taxes_annuelles = [tf._valeur_annee(avis, y, arrete, biens, False)[0] for y in range(n1 - 1, nk)]
    manquante = next((y for y, t in zip(range(n1 - 1, nk), taxes_annuelles) if t is None), None)
    if manquante is not None:
        return {'a_verifier': True, 'avis_manquant': manquante}
    veille = premier[0]['date_debut'] - timedelta(days=1)
    t_avant = taxes_annuelles[0]
    s_six_six = tf.part_de_annee(t_avant, date(n1 - 1, 1, 1), veille, n1 - 1)
    s = s_six_six if premier[1].methode == mtf.METHODE_SIX_SIX else t_avant
    avant = s - (premier[1].correction_centimes or 0)
    obtenu = sum(r.charge_centimes for _e, r in chaine) + sum(r.report_a_nouveau_centimes or 0 for _e, r in chaine)
    part_fin = dernier[1].part_rattachee_centimes
    if part_fin is None:
        return {'a_verifier': True}
    taxes = sum(taxes_annuelles)
    attendu = taxes - avant + part_fin
    return {'juste': obtenu == attendu, 'obtenu': obtenu, 'attendu': attendu, 'taxes': taxes, 'annee_debut': n1 - 1,
            'annee_fin_taxes': nk - 1, 'avant': avant, 'date_avant': veille, 'part_fin': part_fin, 'annee_fin': nk,
            'date_fin': dernier[0]['date_fin'], 'nombre': len(chaine), 'manque_ouverture': s - s_six_six}

def _resultats_exercices(conn, societe, avis, arrete, traitement, biens):
    """Documentation retirée de la version publique."""
    exercices = sorted(_exercices(conn, societe['id_societe']), key=lambda e: e['date_debut'])
    methodes = _methodes_de_page(conn, societe['id_societe'], exercices)
    cloture = _cloture_lisible(societe.get('date_cloture_exercice'))

    def a_corriger(exercice):
        return _exercice_a_corriger(exercice, cloture)

    def message_blocage(exercice):
        return _blocage_exercice(exercice, exercices, cloture)

    pivot = max((e['date_fin'] for e in exercices if arrete and e['date_fin'] <= arrete and not a_corriger(e)
                 and not tf.hors_chaine(e, exercices)), default=None)

    def jugee_a(date_fin):
        if not arrete:
            return None
        return date_fin if pivot is not None and date_fin < pivot else arrete

    resultats = []
    for exercice in exercices:
        message = message_blocage(exercice)
        if message:
            resultats.append((exercice, tf.resultat_a_servir(exercice['date_debut'], exercice['date_fin'], message, traitement),
                              message))
            continue
        chaine = tf.chaine_des_exercices(exercices, exercice)
        if chaine.cause:
            resultats.append((exercice, tf.resultat_a_servir(exercice['date_debut'], exercice['date_fin'], chaine.cause, traitement),
                              chaine.cause))
            continue
        precedent = chaine.precedent
        resultats.append((exercice, tf.charge_taxe_fonciere(
            exercice['date_debut'], exercice['date_fin'], avis, jugee_a(exercice['date_fin']), traitement,
            connaissance_au_precedent=jugee_a(precedent['date_fin']) if precedent and arrete else None,
            debut_precedent=precedent['date_debut'] if precedent else None, biens=biens,
            debut_portion=chaine.debut_portion,
            **mtf.arguments_du_moteur(methodes, exercice, precedent)), ''))
    return list(reversed(resultats))

def _rendre_tf(status=200, erreur=None, issue=None, champs=None, apres_refus=False, traitement_saisi=None, annulation=None,
               arrete_poste=''):
    valeurs = request.form if request.method == 'POST' else request.args
    with get_db_context() as conn:
        ctx = _contexte_tf(conn, valeurs, apres_refus)
        donnees = {'avis': [], 'historique': [], 'resultats': [], 'biens': [], 'compte': None, 'choisi': None,
                   'effectif': tf.TRAITEMENT_PROPOSE, 'propose': True, 'arrete': '', 'erreur_arrete': '', 'ids_annules': set(),
                   'contradictions': (), 'methodes': {}, 'raccord': None}
        if ctx['concernee']:
            id_societe = ctx['id_societe']
            donnees['avis'], donnees['historique'] = atf.lire_avis(conn, id_societe), atf.historique_avis(conn, id_societe)
            donnees['ids_annules'] = {a['annule_id'] for a in donnees['historique'] if a['annule_id'] is not None}
            donnees['choisi'] = atf.traitement_is_choisi(id_societe, conn)
            donnees['effectif'], donnees['propose'] = atf.traitement_is_affiche(id_societe, conn)
            donnees['biens'] = _biens_tf(conn, id_societe)
            donnees['contradictions'] = tf.fiches_qui_contredisent_un_avis(donnees['avis'], donnees['biens'])
            donnees['compte'] = atf.compte_charge_a_payer(id_societe, ctx['societe']['forme_juridique'])
            arrete = (valeurs.get('arrete') or '').strip()
            try:
                arrete = atf.lire_date(arrete, 'Comptes arrêtés le', facultative=True)
            except atf.AvisInvalide as refus:
                donnees['erreur_arrete'], arrete = message_pour_utilisateur(refus), None
            donnees['arrete'] = arrete or ''

            donnees['resultats'] = _resultats_exercices(conn, ctx['societe'], donnees['avis'], arrete, donnees['choisi'],
                                                        donnees['biens'])
            donnees['methodes'] = _methodes_de_page(conn, id_societe,
                                                    sorted(_exercices(conn, id_societe), key=lambda e: e['date_debut']))
            donnees['raccord'] = _raccord_chaine(donnees['resultats'], donnees['avis'], arrete, donnees['biens'])
            if champs is None:
                champs = {c: '' for c in CHAMPS_AVIS}
                cible = (valeurs.get('corrige') or '').strip()
                vivante = next((a for a in donnees['avis'] if str(a['id']) == cible), None) if cible else None
                champs['remplace_id'] = str(vivante['id']) if vivante else ''
                if vivante:
                    champs.update(_champs_depuis_avis(vivante))
                elif not cible:

                    for c in CHAMPS_AVIS:
                        champs[c] = (valeurs.get(c) or '').strip()[:atf.LONGUEUR_MAX_TEXTE]
                    champs['annee'] = champs['annee'][:4]
        elif ctx['etat'] == 'rien':

            donnees['avis'] = atf.lire_avis(conn, ctx['id_societe'])
            donnees['historique'] = atf.historique_avis(conn, ctx['id_societe'])
            donnees['ids_annules'] = {a['annule_id'] for a in donnees['historique'] if a['annule_id'] is not None}
        champs = champs or {c: '' for c in CHAMPS_AVIS}
        champs.setdefault('remplace_id', '')

        en_attente = {} if champs['remplace_id'] else {c: champs[c] for c in CHAMPS_AVIS if champs.get(c)}
        return render_template(
            'comptabilite_taxe_fonciere.html', ctx=ctx, champs=champs, erreur=erreur,
            lien_issue=_lien_issue_tf(issue, ctx['id_societe'], donnees['arrete'] or arrete_poste, en_attente), euros=ib.euros,
            date_fr=ib.date_fr, message_methode=_message_methode, libelle_base=LIBELLE_BASE_TF, traitement_saisi=traitement_saisi,
            traitements=tf.TRAITEMENTS_IS,
            annulation=annulation or {'id': '', 'motif': ''}, en_attente=en_attente, **donnees), status

@bp.route('/taxe-fonciere', methods=['GET', 'POST'])
def taxe_fonciere():
    if request.method == 'GET':
        return _rendre_tf()
    id_societe = (request.form.get('id_societe') or '').strip()
    geste = (request.form.get('geste') or '').strip()
    arrete = (request.form.get('arrete') or '').strip()
    champs = {c: (request.form.get(c) or '').strip() for c in CHAMPS_AVIS}
    champs['remplace_id'] = (request.form.get('remplace_id') or '').strip()
    if geste == 'annuler':
        champs = {c: (request.form.get('attente_' + c) or '').strip() for c in CHAMPS_AVIS}
        champs['remplace_id'] = ''
    traitement = (request.form.get('traitement') or '').strip()
    annulation = {'id': (request.form.get('id_ligne') or '').strip(), 'motif': (request.form.get('motif') or '').strip()}
    id_exercice = (request.form.get('id_exercice') or '').strip()
    methode = (request.form.get('methode') or '').strip()
    imputation = (request.form.get('imputation') or '').strip()
    periode = None
    if geste not in GESTES_TF:
        return _rendre_tf(400, "Geste inconnu : rien n'a été enregistré. Rouvrez la page et recommencez.", None, champs,
                          apres_refus=True, arrete_poste=arrete)
    try:
        with get_db_context(commit=True) as conn:
            atf.societe_connue(conn, id_societe)
            societe = next((s for s in _societes_tf(conn) if s['id_societe'] == id_societe), None)
            if societe is None:
                raise atf.AvisInvalide("Société introuvable : choisissez une société de la liste.")
            etat = _etat_tf(societe)
            if etat == 'cloture_a_renseigner':
                raise atf.AvisInvalide(TEXTE_CLOTURE_A_RENSEIGNER, {'type': 'societe_cloture', 'id': id_societe})
            if etat != 'concernee' and not (etat == 'rien' and geste == 'annuler'):
                raise atf.AvisInvalide("Cette société n'est pas concernée : cet écran ne vaut que pour une société à l'IS "
                                       "dont l'exercice ne finit pas le 31/12. Charge entière de l'année, rien à répartir.")
            if geste == 'traitement':
                if not traitement:
                    raise atf.AvisInvalide("Choisissez un traitement de l'IS (la mise en recouvrement ou le suivi de la "
                                           "comptabilité) avant d'enregistrer : rien n'a été enregistré.")
                atf.ecrire_traitement_is(conn, id_societe, traitement)
            elif geste == 'annuler':
                atf.annuler_avis(conn, id_societe, annulation['id'], annulation['motif'])
            elif geste == 'methode':

                if methode == mtf.METHODE_SIX_SIX:
                    imputation = ''
                mtf.ecrire_methode(conn, id_societe, id_exercice, methode, imputation or None)
                choisi = next(e for e in _exercices(conn, id_societe) if e['id_exercice'] == id_exercice)
                periode = (mtf._jour(choisi['date_debut']).isoformat(), mtf._jour(choisi['date_fin']).isoformat())
            else:
                atf.saisir_avis(conn, id_societe, champs, champs['remplace_id'] or None)
    except atf.AvisInvalide as refus:
        if geste == 'annuler' and (refus.issue or {}).get('type') == 'annuler':
            annulation['id'] = str(refus.issue['id'])
        return _rendre_tf(refus.statut, message_pour_utilisateur(refus), refus.issue, champs, apres_refus=True,
                          traitement_saisi=(traitement or None) if geste == 'traitement' else None,
                          annulation=annulation if geste == 'annuler' else None, arrete_poste=arrete)
    if geste == 'traitement':
        message = "Traitement de l'IS enregistré."
    elif geste == 'annuler' and etat == 'concernee':
        message = "Avis annulé : il ne compte plus, sa trace reste dans la liste. Vous pouvez saisir de nouveau l'avis."
    elif geste == 'annuler':
        message = ("Avis annulé : il ne compte plus, sa trace reste dans la liste. La saisie est fermée tant que la société n'est pas "
                   "concernée.")
    elif geste == 'methode':
        message = _message_methode(*periode)
    elif champs['remplace_id']:
        message = "Avis corrigé : le nouvel avis fait foi, l'ancien reste dans l'historique."
    else:
        message = "Avis enregistré."
    flash(message, 'success')
    rapportee = {c: v for c, v in champs.items() if c in CHAMPS_AVIS and v} if geste == 'annuler' and etat == 'concernee' else {}
    ancre = ('exercice-' + id_exercice) if geste == 'methode' else None
    return redirect(url_for('comptabilite_import.taxe_fonciere', id_societe=id_societe, arrete=arrete or None, _anchor=ancre,
                            **rapportee))

STATUTS_CLOTURE = {cl.A_PASSER: ('À passer', 'text-bg-danger'), cl.PROPOSE: ('Proposé', 'text-bg-primary'),
                   cl.DEJA_PASSE: ('Déjà passé', 'text-bg-success'), cl.RENVOI_CPT3: ('Voir la taxe foncière', 'text-bg-info'),
                   cl.NON_APPLICABLE: ('Sans objet', 'text-bg-light'), cl.A_SERVIR: ('À renseigner', 'text-bg-warning'),
                   cl.INFORMATION: ('Information', 'text-bg-secondary')}

def _texte_base_tf(resultat):
    """Documentation retirée de la version publique."""
    cap = resultat.cap
    if resultat.statut == 'a_servir' or cap.base == 'a_servir':
        return 'à renseigner : %s' % (resultat.raison or 'données manquantes')
    texte = LIBELLE_BASE_TF[cap.base]
    if cap.annee_avis:
        texte += ' %s' % cap.annee_avis
    if cap.date_avis:
        texte += ' (établi le %s)' % ib.date_fr(cap.date_avis)
    return texte

def _calculer_cloture(conn, societe, exercice, arrete, vue):
    """Documentation retirée de la version publique."""
    id_societe = societe['id_societe']
    famille = cd.famille_cloture(conn, id_societe)
    vue['famille'] = famille
    if famille == 'autre':
        vue['message'] = ("Liste non définie pour ce régime : la liste de clôture couvre les sociétés à l'IS, les sociétés à l'IR et "
                          "le BIC au réel.")
        return
    etat = _etat_tf(societe) if famille == 'IS' else 'rien'
    concernee = etat == 'concernee'
    avis = atf.lire_avis(conn, id_societe) if concernee else []
    biens = _biens_tf(conn, id_societe) if concernee else []
    traitement = atf.traitement_is_choisi(id_societe, conn) if concernee else None
    resultats = _resultats_exercices(conn, societe, avis, arrete, traitement, biens)
    _exercice, resultat, _cause = next(t for t in resultats if t[0]['id_exercice'] == exercice['id_exercice'])

    exercices = sorted(_exercices(conn, id_societe), key=lambda e: e['date_debut'])
    lui_meme = next(e for e in exercices if e['id_exercice'] == exercice['id_exercice'])
    blocage = _blocage_exercice(lui_meme, exercices, _cloture_lisible(societe.get('date_cloture_exercice')))
    if blocage:
        vue['message'], vue['lien_exercices'] = blocage, True
        return
    donnees = cd.construire_donnees(conn, id_societe, exercice, famille)
    donnees['exercice_utilisable'] = True
    donnees['tva_active'] = module_actif('tva')
    donnees['tf'] = {'concernee': concernee, 'etat': etat}
    if concernee:
        donnees['tf'].update(statut=resultat.statut, base=_texte_base_tf(resultat),
                             compte=atf.compte_charge_a_payer(id_societe, societe.get('forme_juridique')))
    elif etat == 'cloture_a_renseigner':
        donnees['tf']['base'] = TEXTE_CLOTURE_A_RENSEIGNER
    vue['lignes'] = cl.liste_cloture(famille, exercice['date_debut'], exercice['date_fin'], arrete, donnees)
    vue['liens'] = {
        'taxe_fonciere': url_for('comptabilite_import.taxe_fonciere', id_societe=id_societe, arrete=arrete or None),
        'tva_controle': url_for('tva_controle.controle', societe=id_societe, exercice=exercice['id_exercice']),
        'faits_cloture': url_for('comptabilite_import.faits_cloture', id_societe=id_societe),
        'fiche_societe': url_for('societes.societes_modifier', id_societe=id_societe),
        'copro_2072': '/fiscal/2072/%s?annee=%s' % (quote(str(id_societe), safe=''), str(exercice['date_fin'])[:4])}

@bp.route('/cloture')
def cloture_liste():
    """Documentation retirée de la version publique."""
    valeurs = request.args
    demandee = (valeurs.get('id_societe') or '').strip()
    voulu = (valeurs.get('id_exercice') or '').strip()
    brut_arrete = (valeurs.get('connaissance_au') or '').strip()
    vue = {'famille': '', 'lignes': [], 'message': '', 'lien_exercices': False, 'erreur_arrete': '', 'liens': {}}
    with get_db_context() as conn:
        societes = _societes_tf(conn)
        societe = next((s for s in societes if s['id_societe'] == demandee), None)
        exercices = _exercices(conn, societe['id_societe']) if societe else []
        exercice = next((e for e in exercices if e['id_exercice'] == voulu), None)
        arrete = None
        try:
            arrete = atf.lire_date(brut_arrete, 'Comptes arrêtés le', facultative=True)
        except atf.AvisInvalide as refus:
            vue['erreur_arrete'] = message_pour_utilisateur(refus)
        if societe and exercice and not vue['erreur_arrete']:
            _calculer_cloture(conn, societe, exercice, arrete, vue)
        return render_template('comptabilite_cloture.html', societes=societes, societe=societe, exercices=exercices,
                               exercice=exercice, arrete=arrete or '', brut_arrete=brut_arrete, statuts=STATUTS_CLOTURE,
                               euros=ib.euros, date_fr=ib.date_fr, **vue)

GESTES_FAITS = ('fait', 'annuler')

def _champs_depuis_fait(ligne):
    return {'nature': ligne['nature'], 'dossier': ligne['dossier'], 'date_fait': ligne['date_fait'],
            'annee': str(ligne['annee']) if ligne['annee'] is not None else '',
            'montant': _euros_saisie(ligne['montant_centimes']) if ligne['montant_centimes'] is not None else '',
            'date_mise_en_recouvrement': ligne['date_mise_en_recouvrement'] or '', 'source': ligne['source']}

def _lien_issue_faits(issue, id_societe):
    """Documentation retirée de la version publique."""
    genre = (issue or {}).get('type')
    if genre == 'corriger':
        return url_for('comptabilite_import.faits_cloture', id_societe=id_societe, corrige=issue['id']), 'Corriger ce fait'
    if genre == 'annuler':
        return url_for('comptabilite_import.faits_cloture', id_societe=id_societe, _anchor='ligne-fait-%d' % issue['id']), \
            'Annuler ce fait'
    if genre == 'societe_archivee':
        return _lien_restaurer_societe()
    return None

def _dernier_fait_de_meme_nature(id_societe, identifiant, nature):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        vivante = next((f for f in fc.lire_faits(conn, id_societe) if f['id'] == identifiant), None)
    return vivante if vivante and vivante['nature'] == nature else None

def _rendre_faits(status=200, erreur=None, issue=None, champs=None, annulation=None):
    valeurs = request.form if request.method == 'POST' else request.args
    with get_db_context() as conn:
        societes = _societes_tf(conn)
        demandee = (valeurs.get('id_societe') or '').strip()
        societe = next((s for s in societes if s['id_societe'] == demandee), None)
        id_societe = societe['id_societe'] if societe else ''
        vivants, historique = (fc.lire_faits(conn, id_societe), fc.historique_faits(conn, id_societe)) if societe else ([], [])
        if champs is None:
            champs = {c: '' for c in fc.CHAMPS_FAIT}
            champs['remplace_id'] = ''
            cible = (valeurs.get('corrige') or '').strip()
            vivante = next((f for f in vivants if str(f['id']) == cible), None) if cible else None
            if vivante:
                champs.update(_champs_depuis_fait(vivante))
                champs['remplace_id'] = str(vivante['id'])
        return render_template(
            'comptabilite_faits_cloture.html', societes=societes, societe=societe, id_societe=id_societe, champs=champs,
            erreur=erreur, lien_issue=_lien_issue_faits(issue, id_societe), vivants=vivants, historique=historique,
            ids_annules={f['annule_id'] for f in historique if f['annule_id'] is not None},
            annulation=annulation or {'id': '', 'motif': ''}, natures=[(n, fc.LIBELLES_NATURE[n]) for n in fc.NATURES],
            libelles_nature=fc.LIBELLES_NATURE, euros=ib.euros, date_fr=ib.date_fr), status

@bp.route('/faits-cloture', methods=['GET', 'POST'])
def faits_cloture():
    if request.method == 'GET':
        return _rendre_faits()
    id_societe = (request.form.get('id_societe') or '').strip()
    geste = (request.form.get('geste') or '').strip()
    champs = {c: (request.form.get(c) or '').strip() for c in fc.CHAMPS_FAIT}
    champs['remplace_id'] = (request.form.get('remplace_id') or '').strip()
    annulation = {'id': (request.form.get('id_ligne') or '').strip(), 'motif': (request.form.get('motif') or '').strip()}
    if geste not in GESTES_FAITS:
        return _rendre_faits(400, "Geste inconnu : rien n'a été enregistré. Rouvrez la page et recommencez.", None, champs)
    try:
        with get_db_context(commit=True) as conn:
            if geste == 'annuler':
                fc.annuler_fait(conn, id_societe, annulation['id'], annulation['motif'])
            else:
                fc.saisir_fait(conn, id_societe, champs, champs['remplace_id'] or None)
    except fc.FaitInvalide as refus:
        if geste == 'annuler' and (refus.issue or {}).get('type') == 'annuler':
            annulation['id'] = str(refus.issue['id'])
        erreur = message_pour_utilisateur(refus)
        issue = refus.issue
        if geste == 'fait' and (refus.issue or {}).get('type') == 'ressaisir':
            champs['remplace_id'] = ''
        elif geste == 'fait' and (refus.issue or {}).get('type') == 'corriger':
            dernier = _dernier_fait_de_meme_nature(id_societe, refus.issue['id'], champs['nature'])
            if dernier:
                champs['remplace_id'] = str(dernier['id'])
                erreur += (" Le formulaire ci-dessous vise maintenant la saisie n° %d avec vos valeurs : vérifiez-les puis enregistrez."
                           % dernier['id'])

                issue = None
        return _rendre_faits(refus.statut, erreur, issue, champs if geste == 'fait' else None,
                             annulation if geste == 'annuler' else None)
    if geste == 'annuler':
        flash("Fait annulé : il ne compte plus, sa trace reste dans la liste. Vous pouvez le saisir de nouveau.", 'success')
    elif champs['remplace_id']:
        flash("Fait corrigé : le nouveau fait fait foi, l'ancien reste dans l'historique.", 'success')
    else:
        flash("Fait enregistré.", 'success')
    return redirect(url_for('comptabilite_import.faits_cloture', id_societe=id_societe))
