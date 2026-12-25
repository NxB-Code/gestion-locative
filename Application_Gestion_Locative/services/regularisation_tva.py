"""Documentation retirée de la version publique."""
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from services import controle_tva as ct
from services import import_balance as ib

SEUIL_DROITS_EXERCICE_ANTERIEUR_CENTIMES = 400_000
TAUX_PDM = (2000, 1000, 550, 210)
LIBELLES_TAUX = {2000: '20 %', 1000: '10 %', 550: '5,5 %', 210: '2,1 %'}

SENS_TRESOR = 'tresor'
SENS_CONTRIBUABLE = 'contribuable'
SENS = (SENS_TRESOR, SENS_CONTRIBUABLE)
REPONSES_ORIGINE = ('a_payer', 'credit_libre', 'credit_consomme', 'credit_rembourse', 'ne_sait_pas')

VOIE_SIMPLE_PRECISION = 'simple_precision'
VOIE_SIMPLE_SANS_PRECISION = 'simple_sans_precision'
VOIE_RECTIFICATIVE = 'rectificative'
VOIE_CONTRIBUABLE = 'contribuable'
VOIES_SIMPLES = (VOIE_SIMPLE_PRECISION, VOIE_SIMPLE_SANS_PRECISION)

PHRASE_GUIDE = "Le logiciel guide : il ne dépose ni ne modifie aucune CA3 et ne passe aucune écriture."
PHRASE_BONNE_FOI = "Voie ouverte à une omission de bonne foi sur une CA3 déposée ; sinon, voir le cabinet."
TEXTE_EXERCICE_CLOS = "Exercice d'origine clos : il ne reçoit aucune écriture."
TEXTE_COMPTABLE_EN_COURS = "Dans les comptes : la recette se passe dans l'exercice en cours (voir le cabinet)."
TEXTE_COMPTABLE_NON_VERROUILLE = ("L'exercice d'origine n'est pas verrouillé dans le logiciel : voir le cabinet pour "
                                  "l'exercice où passer la recette.")

MODELE_EXERCICE_ARCHIVE = "L'exercice qui contient le %s est archivé : la saisie y est fermée (aucun écran ne le désarchive encore)"
MESSAGE_PAS_ENCORE_DECLAREE = "Cette période n'est pas encore déclarée : ajoutez la recette à sa CA3."
MESSAGE_FUTUR = "Date de découverte : une découverte ne se date pas dans le futur."
TEXTE_INTERET_DU = "L'intérêt de retard reste dû (montant à vérifier avec votre cabinet)."
TEXTE_INTERET_PEUT_ETRE = "Un intérêt de retard peut être dû."
TEXTE_ALERTE_FAITES = ("Des omissions de cet exercice ont déjà été régularisées par la voie simple ; le total dépasse "
                       "%s : signalez-le au cabinet.")
TEXTE_CONTRIBUABLE = ("TVA déclarée en trop : la voie simple ne s'applique pas. Avec un avoir daté dans une période non encore "
                      "déclarée, la régularisation se fait sur la CA3 de cette période ; sans pièce, une réclamation est possible "
                      "(délai : voir le cabinet).")

ETATS_CLOS = ('verrouille', 'arrete', 'herite')

SOURCE_240_245 = "BOI-TVA-DECLA-20-20-20-10 § 240 et 245"
SOURCE_245 = "BOI-TVA-DECLA-20-20-20-10 § 245"
SOURCE_B6 = "BOI-TVA-DECLA-20-20-20-10 § 240 ; BOI-DJC-OA-20-10-30 § 55 (adhérents d'un organisme agréé)"
SOURCE_PRUDENCE = "prudence ; § 250"
SOURCE_LECTURE_PRUDENTE = "Lecture prudente du logiciel ; § 250"
SOURCE_CONTRIBUABLE = "R-063 ; § 240 ne vise que les recettes omises"

@dataclass
class Contexte:
    """Documentation retirée de la version publique."""
    id_societe: str = ''
    societe_archivee: bool = False
    concernee: bool = True
    periodicite: str | None = None
    exercices: list = field(default_factory=list)
    exercices_archives: list = field(default_factory=list)
    ca3: list = field(default_factory=list)
    omissions: list = field(default_factory=list)
    textes_comptables: dict = field(default_factory=dict)

@dataclass
class Decision:
    refus: tuple | None = None
    question: tuple | None = None
    branche: str = ''
    voie: str = ''
    raison: str = ''
    fait: bool = False
    sens: str = ''
    p_o: tuple | None = None
    p_d: tuple | None = None
    e_o: dict | None = None
    e_d: dict | None = None
    en_cours: bool = False
    nature: str = ''
    source_nature: str = ''
    r: str = ''
    k: str = ''
    periode_consommation: tuple | None = None
    periode_remboursement: tuple | None = None
    periode_obstacle: tuple | None = None
    s_centimes: int = 0
    credit_centimes: int = 0
    mention: str | None = None
    depot_p_d: str = ''
    cumul_centimes: int = 0
    voie_changee: bool = False
    cause_voie_changee: str = ''
    avertissements: list = field(default_factory=list)
    interet: str = ''
    texte_comptable: str = ''
    taux_pdm: int = 0
    base_centimes: int = 0
    tva_centimes: int = 0
    reponse_origine: str | None = None
    doublon_id: int | None = None
    faite: dict | None = None
    issue: dict | None = None

def _veille(iso):
    return (date.fromisoformat(iso) - timedelta(days=1)).isoformat()

def _lendemain(iso):
    return (date.fromisoformat(iso) + timedelta(days=1)).isoformat()

def periode_contenant(jour, periodicite, exercice):
    """Documentation retirée de la version publique."""
    d = date.fromisoformat(jour)
    if periodicite == ct.PERIODICITE_MENSUELLE:
        return date(d.year, d.month, 1).isoformat(), ct._fin_de_mois(d.year, d.month).isoformat()
    if periodicite == ct.PERIODICITE_TRIMESTRIELLE:
        m = (d.month - 1) // 3 * 3 + 1
        return date(d.year, m, 1).isoformat(), ct._fin_de_mois(d.year, m + 2).isoformat()
    if periodicite == ct.PERIODICITE_ANNUELLE and exercice:
        return exercice['date_debut'], exercice['date_fin']
    return None

def exercices_contenant(exercices, jour):
    """Documentation retirée de la version publique."""
    return [e for e in exercices if e['date_debut'] <= jour <= e['date_fin']]

def _periode_de(ligne):
    return ligne['periode_debut'], ligne['periode_fin']

def _libelle_exercice(exercice):
    return "du %s au %s" % (ib.date_fr(exercice['date_debut']), ib.date_fr(exercice['date_fin']))

def _etiquette(periode):
    return ct.etiquette_periode(periode[0], periode[1]) if periode else ''

def _credit_euros(ca3):
    """Documentation retirée de la version publique."""
    return ca3['credit_a_reporter_euros'] if ca3.get('l25_euros') is None else ca3['l25_euros']

def nature_origine(ca3_origine, reponse):
    """Documentation retirée de la version publique."""
    if ca3_origine is not None:
        if ca3_origine['net_a_payer_euros'] > 0:
            return 'debitrice', 'registre'
        if _credit_euros(ca3_origine) > 0:
            return 'creditrice', 'registre'
        return 'nulle', 'registre'
    if reponse == 'a_payer':
        return 'debitrice', 'reponse'
    if reponse in ('credit_libre', 'credit_consomme', 'credit_rembourse'):
        return 'creditrice', 'reponse'
    return 'inconnue', 'reponse'

def _parcours(ca3_vigueur, debut, fin_exclue):
    """Documentation retirée de la version publique."""
    if debut >= fin_exclue:
        return [], True
    fin_incluse = _veille(fin_exclue)
    recoupent = sorted((c for c in ca3_vigueur if c['periode_debut'] < fin_exclue and c['periode_fin'] >= debut),
                       key=lambda c: (c['periode_debut'], c['periode_fin']))
    curseur, evenements, couverte = debut, [], True
    for c in recoupent:
        if c['periode_debut'] > curseur:
            evenements.append(('lacune', (curseur, min(_veille(c['periode_debut']), fin_incluse))))
            couverte = False
        elif c['periode_debut'] < curseur:
            evenements.append(('anomalie', c))
            couverte = False
        if c['periode_fin'] > fin_incluse and c['periode_debut'] >= curseur:
            evenements.append(('anomalie', c))
            couverte = False
        evenements.append(('ca3', c))
        curseur = max(curseur, _lendemain(c['periode_fin']))
    if curseur <= fin_incluse:
        evenements.append(('lacune', (curseur, fin_incluse)))
        couverte = False
    return evenements, couverte

def fenetre_couverte(ca3_vigueur, debut, fin_exclue):
    """Documentation retirée de la version publique."""
    return _parcours(ca3_vigueur, debut, fin_exclue)[1]

def premiere_lacune(ca3_vigueur, debut, fin_exclue):
    """Documentation retirée de la version publique."""
    for genre, valeur in _parcours(ca3_vigueur, debut, fin_exclue)[0]:
        if genre == 'lacune':
            return valeur
        if genre == 'anomalie':
            return _periode_de(valeur)
    return None

def _premier_obstacle_l26(ca3_vigueur, debut, fin_exclue):
    """Documentation retirée de la version publique."""
    for genre, valeur in _parcours(ca3_vigueur, debut, fin_exclue)[0]:
        if genre == 'lacune':
            return valeur
        if genre == 'anomalie' or (genre == 'ca3' and valeur.get('l26_euros') is None):
            return _periode_de(valeur)
    return None

def _recoupent(ca3_vigueur, debut, fin_exclue):
    return sorted((c for c in ca3_vigueur if c['periode_debut'] < fin_exclue and c['periode_fin'] >= debut),
                  key=lambda c: (c['periode_debut'], c['periode_fin']))

def remboursement(ca3_vigueur, p_o, p_d, source_nature, reponse):
    """Documentation retirée de la version publique."""
    debut, fin_exclue = p_o[0], p_d[0]
    if any((c.get('l26_euros') or 0) > 0 for c in _recoupent(ca3_vigueur, debut, fin_exclue)):
        return 'oui'
    if source_nature == 'reponse':
        return 'oui' if reponse == 'credit_rembourse' else 'non'
    evenements, couverte = _parcours(ca3_vigueur, debut, fin_exclue)
    if couverte and all(c.get('l26_euros') is not None for genre, c in evenements if genre == 'ca3'):
        return 'non'
    return 'inconnu'

def _premiere_l26(ca3_vigueur, p_o, p_d):
    """Documentation retirée de la version publique."""
    for c in _recoupent(ca3_vigueur, p_o[0], p_d[0]):
        if (c.get('l26_euros') or 0) > 0:
            return _periode_de(c)
    return None

def tva_sur_le_meme_credit(omissions_statut, p_o, en_plus):
    """Documentation retirée de la version publique."""
    total = sum(o['tva_centimes'] for o in omissions_statut if o['statut'] == 'a_faire' and _periode_de(o) == tuple(p_o))
    if en_plus is not None and _periode_de(en_plus) == tuple(p_o) and not _deja_la(omissions_statut, en_plus):
        total += en_plus['tva_centimes']
    return total

def _deja_la(omissions_statut, examinee):
    return examinee.get('id') is not None and any(o['id'] == examinee['id'] for o in omissions_statut)

def credit_consomme(ca3_vigueur, p_o, p_d, s_centimes, source_nature, reponse):
    """Documentation retirée de la version publique."""
    debut, fin_exclue = _lendemain(p_o[1]), p_d[0]
    evenements, _couverte = _parcours(ca3_vigueur, debut, fin_exclue)
    premiere_manquante = None
    for genre, valeur in evenements:
        if genre == 'ca3' and (valeur['net_a_payer_euros'] > 0 or valeur['credit_a_reporter_euros'] * 100 < s_centimes):
            return 'oui', _periode_de(valeur)
        if genre in ('lacune', 'anomalie') and premiere_manquante is None:
            premiere_manquante = valeur if genre == 'lacune' else _periode_de(valeur)
    if source_nature == 'reponse':
        return ('oui', None) if reponse == 'credit_consomme' else ('non', None)
    if premiere_manquante is not None:
        return 'inconnu', premiere_manquante
    return 'non', None

def depot_p_d(ca3_vigueur, p_d, jour, periodicite, exercices):
    """Documentation retirée de la version publique."""
    if p_d is None:
        return 'non'
    if any(_periode_de(c) == tuple(p_d) for c in ca3_vigueur):
        return 'registre'
    exercice_jour = next(iter(exercices_contenant(exercices, jour)), None)
    du_jour = periode_contenant(jour, periodicite, exercice_jour)
    if periodicite == ct.PERIODICITE_ANNUELLE:
        precedente = None
        if exercice_jour:
            veille = _veille(exercice_jour['date_debut'])
            precedent = next(iter(exercices_contenant(exercices, veille)), None)
            precedente = (precedent['date_debut'], precedent['date_fin']) if precedent else None
    else:
        precedente = ct.periode_precedente(jour, periodicite)
    return 'non' if tuple(p_d) in (du_jour, precedente) else 'presumee'

def omissions_avec_statut(lignes):
    """Documentation retirée de la version publique."""
    visees = {l['vise_id'] for l in lignes if l['geste'] == 'annulation'}
    faites = {l['vise_id']: l for l in lignes if l['geste'] == 'faite' and l['id'] not in visees}
    resultat = []
    for l in lignes:
        if l['geste'] != 'omission':
            continue
        if l['id'] in visees:
            statut, faite = 'annulee', None
        elif l['id'] in faites:
            statut, faite = 'faite', faites[l['id']]
        else:
            statut, faite = 'a_faire', None
        resultat.append({**l, 'statut': statut, 'faite': faite})
    return resultat

def _dans(exercice, periode_fin):
    return exercice['date_debut'] <= periode_fin <= exercice['date_fin']

def cumul_exercice(omissions, exercice, en_plus):
    """Documentation retirée de la version publique."""
    if exercice is None:
        return 0
    total = sum(o['tva_centimes'] for o in omissions if o['statut'] != 'annulee' and _dans(exercice, o['periode_fin']))
    if en_plus is not None and _dans(exercice, en_plus['periode_fin']) and not _deja_la(omissions, en_plus):
        total += en_plus['tva_centimes']
    return total

def alerte_faites_simple(omissions, exercice, en_plus=None):
    """Documentation retirée de la version publique."""
    if exercice is None or cumul_exercice(omissions, exercice, en_plus) <= SEUIL_DROITS_EXERCICE_ANTERIEUR_CENTIMES:
        return False
    return any(o['statut'] == 'faite' and _dans(exercice, o['periode_fin']) and o['faite']['voie_suivie'] == 'simple'
               for o in omissions)

def omission_identique(omissions_statut, saisie):
    """Documentation retirée de la version publique."""
    for o in omissions_statut:
        if (o['statut'] != 'annulee' and _periode_de(o) == (saisie['periode_debut'], saisie['periode_fin'])
                and o['taux_pdm'] == saisie['taux_pdm'] and o['tva_centimes'] == saisie['tva_centimes']
                and o['id'] != saisie.get('id')):
            return o['id']
    return None

def euros_sans_centimes(centimes):
    """Documentation retirée de la version publique."""
    signe = '-' if centimes < 0 else ''
    entier = (abs(int(centimes)) + 50) // 100
    return '%s%s €' % (signe, '{:,}'.format(entier).replace(',', ' '))

def _eur(centimes):
    return ib.euros(centimes)

def ecart_tva(saisie):
    """Documentation retirée de la version publique."""
    attendue = (saisie['base_centimes'] * saisie['taux_pdm'] + 5000) // 10000
    return abs(saisie['tva_centimes'] - attendue) > 1

_MODELE_CHEVAUCHEMENT = ("Plusieurs exercices de cette société contiennent le %s (chevauchement à vérifier) : corrigez leurs dates "
                         "dans « Comptes et exercices ».")

def _refus(code, message, issue=None):
    return Decision(refus=(code, message, issue))

def _refus_exercice(jour, issue_type='exercice'):
    return ("Aucun exercice de cette société ne contient le %s : créez l'exercice dans « Comptes et exercices »."
            % ib.date_fr(jour), {'type': issue_type})

def _en_plus(saisie):
    """Documentation retirée de la version publique."""
    if saisie.get('id') is not None:
        return None
    return {'id': None, 'periode_debut': saisie['periode_debut'], 'periode_fin': saisie['periode_fin'],
            'tva_centimes': saisie['tva_centimes'], 'taux_pdm': saisie['taux_pdm'], 'statut': 'a_faire'}

def _texte_comptable(d, ctx):
    etat = (d.e_o or {}).get('etat')
    if etat in ETATS_CLOS:
        return TEXTE_EXERCICE_CLOS + ' ' + ctx.textes_comptables.get(d.e_o['id_exercice'], '')
    if d.en_cours:
        return TEXTE_COMPTABLE_EN_COURS
    return TEXTE_COMPTABLE_NON_VERROUILLE

def _premiere_periode(obstacle, ctx, ca3_vigueur):
    """Documentation retirée de la version publique."""
    if obstacle is None or any(_periode_de(c) == tuple(obstacle) for c in ca3_vigueur):
        return obstacle
    exercice = next(iter(exercices_contenant(ctx.exercices, obstacle[0])), None)
    periode = periode_contenant(obstacle[0], ctx.periodicite, exercice)
    return (obstacle[0], min(periode[1], obstacle[1])) if periode else obstacle

def _brancher(d, saisie, ctx, ca3_vigueur, omissions, en_plus, jour):
    """Documentation retirée de la version publique."""
    d.cumul_centimes = cumul_exercice(omissions, d.e_o, en_plus)
    d.mention, d.r, d.k, d.periode_consommation, d.periode_remboursement, d.periode_obstacle = None, '', '', None, None, None
    d.s_centimes, d.issue, d.credit_centimes = 0, None, 0
    reponse = saisie.get('reponse_origine')
    if d.nature == 'inconnue':
        d.branche, d.voie, d.raison = 'B8', VOIE_RECTIFICATIVE, 'nature_inconnue'
        d.issue = {'type': 'saisir_ca3', 'debut': d.p_o[0], 'fin': d.p_o[1]}
        return
    if d.nature == 'creditrice':
        d.s_centimes = tva_sur_le_meme_credit(omissions, d.p_o, en_plus)
        d.r = remboursement(ca3_vigueur, d.p_o, d.p_d, d.source_nature, reponse)
        if d.r == 'oui':
            d.branche, d.voie, d.raison = 'B4', VOIE_RECTIFICATIVE, 'remboursement'
            d.periode_remboursement = _premiere_l26(ca3_vigueur, d.p_o, d.p_d)
            return
        if d.r == 'inconnu':
            d.branche, d.voie, d.raison = 'B5', VOIE_RECTIFICATIVE, 'remboursement_inconnu'
            d.periode_obstacle = _premiere_periode(_premier_obstacle_l26(ca3_vigueur, d.p_o[0], d.p_d[0]), ctx, ca3_vigueur)
            d.issue = {'type': 'saisir_ca3', 'debut': d.periode_obstacle[0], 'fin': d.periode_obstacle[1]}
            return
        d.k, d.periode_consommation = credit_consomme(ca3_vigueur, d.p_o, d.p_d, d.s_centimes, d.source_nature, reponse)
        if d.source_nature == 'registre':
            origine = next(c for c in ca3_vigueur if _periode_de(c) == tuple(d.p_o))
            d.credit_centimes = _credit_euros(origine) * 100
        insuffisant = d.source_nature == 'registre' and d.s_centimes > d.credit_centimes
        if d.k == 'non' and not insuffisant:
            d.branche, d.voie, d.raison = 'B6', VOIE_SIMPLE_SANS_PRECISION, 'credit_libre'
            return
        d.mention = ('credit_insuffisant' if insuffisant
                     else 'credit_consomme' if d.k == 'oui' else 'credit_consomme_inconnu')
        if d.mention == 'credit_consomme_inconnu' and d.periode_consommation:
            d.periode_consommation = _premiere_periode(d.periode_consommation, ctx, ca3_vigueur)
            d.issue = {'type': 'saisir_ca3', 'debut': d.periode_consommation[0], 'fin': d.periode_consommation[1]}

    if d.en_cours:
        d.branche, d.voie, d.raison = 'B1', VOIE_SIMPLE_PRECISION, 'en_cours'
    elif d.cumul_centimes <= SEUIL_DROITS_EXERCICE_ANTERIEUR_CENTIMES:
        d.branche, d.voie, d.raison = 'B2', VOIE_SIMPLE_PRECISION, 'cumul_sous_plafond'
    else:
        d.branche, d.voie, d.raison = 'B3', VOIE_RECTIFICATIVE, 'cumul_au_dela'

def _surcharge_depot(d, ctx, ca3_vigueur, jour):
    """Documentation retirée de la version publique."""
    d.depot_p_d = depot_p_d(ca3_vigueur, d.p_d, jour, ctx.periodicite, ctx.exercices)
    if d.voie in VOIES_SIMPLES and d.depot_p_d != 'non':
        d.branche, d.voie = 'B9', VOIE_RECTIFICATIVE
        d.raison = 'periode_decouverte_deposee' if d.depot_p_d == 'registre' else 'periode_decouverte_presumee'

def _interet(d):
    sans_mention = d.mention is None
    return 'reste_du' if (d.branche in ('B1', 'B2', 'B3') and sans_mention and d.nature == 'debitrice') else 'peut_etre_du'

def decider(saisie, ctx, aujourdhui):
    """Documentation retirée de la version publique."""

    if saisie.get('statut') == 'faite':
        return Decision(fait=True, faite=saisie.get('faite'), sens=SENS_TRESOR, p_o=(saisie['periode_debut'], saisie['periode_fin']),
                        taux_pdm=saisie['taux_pdm'], base_centimes=saisie['base_centimes'], tva_centimes=saisie['tva_centimes'])

    if saisie.get('refus_lecture'):
        code, message = saisie['refus_lecture']
        return _refus(code, message)
    d_ = saisie['date_decouverte']
    p_o = (saisie['periode_debut'], saisie['periode_fin'])
    sens = saisie['sens']

    if d_ > aujourdhui:
        return _refus('D4', MESSAGE_FUTUR)

    if p_o[1] >= d_:
        return _refus('D8', MESSAGE_PAS_ENCORE_DECLAREE)
    ouverts_o = exercices_contenant(ctx.exercices, p_o[1])
    ouverts_d = exercices_contenant(ctx.exercices, d_)
    if sens == SENS_TRESOR:

        if not ouverts_o and exercices_contenant(ctx.exercices_archives, p_o[1]):
            return _refus('D9', MODELE_EXERCICE_ARCHIVE % ib.date_fr(p_o[1]), {'type': 'exercice_archive'})
        if not ouverts_d and exercices_contenant(ctx.exercices_archives, d_):
            return _refus('D10', MODELE_EXERCICE_ARCHIVE % ib.date_fr(d_), {'type': 'exercice_archive'})

    if ctx.societe_archivee:
        return _refus('C1', "Cette société est archivée : désarchivez-la d'abord pour régulariser sa TVA.",
                      {'type': 'societe_archivee', 'id': ctx.id_societe})
    if not ctx.concernee:
        return _refus('C2', "Non assujettie à la TVA : rien à régulariser. Si elle l'est, cochez la case sur la fiche.",
                      {'type': 'fiche_assujetti', 'id': ctx.id_societe})
    if sens == SENS_CONTRIBUABLE:
        return Decision(branche='B0', voie=VOIE_CONTRIBUABLE, sens=sens, p_o=p_o, taux_pdm=saisie['taux_pdm'],
                        base_centimes=saisie['base_centimes'], tva_centimes=saisie['tva_centimes'], interet='peut_etre_du')
    if ctx.periodicite is None:
        return _refus('C3', "La périodicité de la TVA n'est pas renseignée : réglez-la sur la fiche de la société.",
                      {'type': 'fiche_periodicite', 'id': ctx.id_societe})
    if not ouverts_o:
        message, issue = _refus_exercice(p_o[1])
        return _refus('C4', message, issue)
    if len(ouverts_o) > 1:
        return _refus('C6', _MODELE_CHEVAUCHEMENT % ib.date_fr(p_o[1]), {'type': 'exercice'})
    e_o = ouverts_o[0]
    ca3_vigueur = ct.ca3_en_vigueur(ctx.ca3)

    p_d = None if ctx.periodicite == ct.PERIODICITE_ANNUELLE else periode_contenant(d_, ctx.periodicite, None)
    if p_d is None and len(ouverts_d) == 1:
        p_d = periode_contenant(d_, ctx.periodicite, ouverts_d[0])
    if p_d is not None and p_o[1] >= p_d[0]:
        return _refus('D8', MESSAGE_PAS_ENCORE_DECLAREE)

    if p_o not in ct.periodes_attendues(e_o, ctx.periodicite) and not any(_periode_de(c) == p_o for c in ca3_vigueur):
        return _refus('D11', "Cette période n'est pas une période de CA3 de la société (périodicité %s) : choisissez la période "
                             "exacte d'une CA3." % ctx.periodicite)
    if not ouverts_d:
        message, issue = _refus_exercice(d_)
        return _refus('C5', message, issue)
    if len(ouverts_d) > 1:
        return _refus('C6', _MODELE_CHEVAUCHEMENT % ib.date_fr(d_), {'type': 'exercice'})
    e_d = ouverts_d[0]
    ca3_origine = next((c for c in ca3_vigueur if _periode_de(c) == p_o), None)
    reponse = saisie.get('reponse_origine') or None
    if ca3_origine is None and reponse is None:
        return Decision(question=('Q-a', "Comment était la CA3 de %s ?" % _etiquette(p_o),
                                  {'type': 'saisir_ca3', 'debut': p_o[0], 'fin': p_o[1]}))
    omissions = omissions_avec_statut(ctx.omissions)
    en_plus = _en_plus(saisie)
    d = Decision(sens=sens, p_o=p_o, p_d=p_d, e_o=e_o, e_d=e_d, en_cours=e_o['id_exercice'] == e_d['id_exercice'],
                 taux_pdm=saisie['taux_pdm'], base_centimes=saisie['base_centimes'], tva_centimes=saisie['tva_centimes'],
                 reponse_origine=reponse)
    d.nature, d.source_nature = nature_origine(ca3_origine, reponse)
    _brancher(d, saisie, ctx, ca3_vigueur, omissions, en_plus, aujourdhui)
    plein = replace(d)
    _surcharge_depot(d, ctx, ca3_vigueur, aujourdhui)

    if saisie.get('id') is not None:
        restreint = replace(plein)
        _brancher(restreint, saisie, ctx, ca3_vigueur, [o for o in omissions if o['id'] <= saisie['id']], None, aujourdhui)
        _surcharge_depot(restreint, ctx, ca3_vigueur, aujourdhui)
        if restreint.branche != d.branche:
            d.voie_changee = True
            d.cause_voie_changee = ('cumul' if d.branche == 'B3' else 'credit' if d.mention == 'credit_insuffisant'
                                    else 'credit_restant' if d.mention in ('credit_consomme', 'credit_consomme_inconnu') else 'autre')

    if not d.en_cours and alerte_faites_simple(omissions, e_o, en_plus):
        d.avertissements.append('faites_simple_au_dela')
    if ecart_tva(saisie):
        d.avertissements.append('tva_ecart')
    d.doublon_id = omission_identique(omissions, saisie)
    d.interet = _interet(d)
    d.texte_comptable = _texte_comptable(d, ctx)
    return d

def _phrase_interet(d):
    return TEXTE_INTERET_DU if d.interet == 'reste_du' else TEXTE_INTERET_PEUT_ETRE

def _plafond():
    return _eur(SEUIL_DROITS_EXERCICE_ANTERIEUR_CENTIMES)

def _mention(d):
    if d.mention == 'credit_insuffisant':
        return "la TVA oubliée sur ce crédit (%s) dépasse le crédit déclaré (%s)" % (_eur(d.s_centimes), _eur(d.credit_centimes))
    if d.mention == 'credit_consomme':
        if d.periode_consommation:
            return ("ce crédit a été utilisé ou est descendu sous la TVA oubliée sur la CA3 de %s"
                    % _etiquette(d.periode_consommation))
        return "ce crédit a été utilisé ou est descendu sous la TVA oubliée (selon votre réponse)"
    return ("la CA3 de %s manque au registre : le logiciel ne sait pas si le crédit a été utilisé"
            % _etiquette(d.periode_consommation))

def source_tva(d):
    """Documentation retirée de la version publique."""
    if d.branche == 'B0':
        return SOURCE_CONTRIBUABLE
    if d.mention is not None and d.branche in ('B1', 'B2', 'B3'):
        return SOURCE_LECTURE_PRUDENTE
    return {'B1': SOURCE_240_245, 'B2': SOURCE_240_245, 'B3': SOURCE_245, 'B6': SOURCE_B6}.get(d.branche, SOURCE_PRUDENCE)

def _raison(d):
    if d.raison == 'cumul_au_dela':
        return "le cumul de l'exercice %s atteint %s, au-delà de %s" % (_libelle_exercice(d.e_o), _eur(d.cumul_centimes), _plafond())
    if d.raison == 'remboursement':
        return ("un remboursement de crédit a été demandé depuis (ligne 26 de la CA3 de %s)" % _etiquette(d.periode_remboursement)
                if d.periode_remboursement else "un remboursement de crédit a été demandé depuis (selon votre réponse)")
    if d.raison == 'remboursement_inconnu':
        return ("le logiciel ne sait pas si un remboursement a été demandé depuis : la CA3 de %s manque au registre ou n'a pas "
                "sa ligne 26" % _etiquette(d.periode_obstacle))
    if d.raison == 'nature_inconnue':
        return "la CA3 d'origine n'est pas au registre et sa nature n'est pas connue"
    if d.raison == 'periode_decouverte_deposee':
        return ("la CA3 de %s est déposée : si elle porte déjà cette recette, marquez « Fait » ; sinon, rectificative de %s"
                % (_etiquette(d.p_d), _etiquette(d.p_o)))
    return ("la CA3 de %s est échue depuis plus d'une période : le logiciel la tient pour déposée. Si elle porte déjà cette "
            "recette, marquez « Fait » ; sinon, rectificative de %s" % (_etiquette(d.p_d), _etiquette(d.p_o)))

def texte_voie_changee(d):
    """Documentation retirée de la version publique."""
    if d.cause_voie_changee == 'cumul':
        return "Le cumul de l'exercice a franchi %s depuis la saisie." % _plafond()
    if d.cause_voie_changee == 'credit':
        return "D'autres omissions sur le même crédit dépassent le crédit déclaré."
    if d.cause_voie_changee == 'credit_restant':
        return "D'autres omissions sur le même crédit dépassent le crédit restant sur une CA3 suivante."
    return "La voie a changé depuis la saisie."

def texte_tva(d):
    """Documentation retirée de la version publique."""
    if d.refus or d.question or d.fait:
        return ''
    if d.branche == 'B0':
        return TEXTE_CONTRIBUABLE + '\nSource : ' + source_tva(d) + '.'
    lignes = []
    if d.mention is not None:
        lignes.append("Lecture prudente du logiciel : la CA3 de %s était en crédit, mais %s. Le texte (§ 240) ne vise que le "
                      "crédit non imputable : le logiciel applique la voie d'une CA3 à payer. Une CA3 rectificative reste "
                      "toujours permise (§ 250)." % (_etiquette(d.p_o), _mention(d)))
    montants = "%s de recettes à %s, %s de TVA" % (_eur(d.base_centimes), LIBELLES_TAUX[d.taux_pdm], _eur(d.tva_centimes))
    if d.voie == VOIE_RECTIFICATIVE:
        lignes.append("Déposez une CA3 rectificative de %s, présentée comme rectificative : %s." % (_etiquette(d.p_o), _raison(d)))
    elif d.voie == VOIE_SIMPLE_SANS_PRECISION:
        selon = ' (selon votre réponse)' if d.source_nature == 'reponse' else ''
        lignes.append("Ajoutez à la CA3 de %s : %s. La CA3 de %s était en crédit%s, sans remboursement demandé depuis, et ce crédit "
                      "est resté au moins égal à la TVA oubliée jusqu'à la découverte : le texte n'exige aucune précision ; les "
                      "indiquer au cadre « correspondance » reste prudent." % (_etiquette(d.p_d), montants, _etiquette(d.p_o), selon))
    else:
        lignes.append("Ajoutez à la CA3 de %s : %s. Au cadre « correspondance », indiquez les recettes omises par taux, la TVA "
                      "et la période d'origine (%s)." % (_etiquette(d.p_d), montants, _etiquette(d.p_o)))
    lignes.append(_phrase_interet(d))
    if d.branche == 'B2':
        lignes.append("Exercice %s : %s régularisés pour un plafond de %s." % (_libelle_exercice(d.e_o), _eur(d.cumul_centimes),
                                                                                _plafond()))
    if 'faites_simple_au_dela' in d.avertissements:
        lignes.append(TEXTE_ALERTE_FAITES % _plafond())
    lignes.append('Source : ' + source_tva(d) + '.')
    return '\n'.join(lignes)

def saisie_depuis_ligne(ligne):
    """Documentation retirée de la version publique."""
    return {'id': ligne['id'], 'statut': ligne['statut'], 'faite': ligne['faite'], 'sens': ligne['sens'],
            'periode_debut': ligne['periode_debut'], 'periode_fin': ligne['periode_fin'], 'taux_pdm': ligne['taux_pdm'],
            'base_centimes': ligne['base_centimes'], 'tva_centimes': ligne['tva_centimes'],
            'date_decouverte': ligne['date_decouverte'], 'reponse_origine': ligne['reponse_origine']}

def vue_liste(ctx, aujourdhui):
    """Documentation retirée de la version publique."""
    omissions = omissions_avec_statut(ctx.omissions)
    blocs, total = [], 0
    exercices = sorted(ctx.exercices, key=lambda e: e['date_debut'], reverse=True)
    for exercice in exercices + [None]:
        lignes = [o for o in omissions if (exercice is not None and _dans(exercice, o['periode_fin']))
                  or (exercice is None and not any(_dans(e, o['periode_fin']) for e in exercices))]
        if not lignes:
            continue
        visibles = [o for o in lignes if o['statut'] != 'annulee']
        en_cours = bool(exercice) and exercice['date_debut'] <= aujourdhui <= exercice['date_fin']
        cumul = cumul_exercice(omissions, exercice, None)
        bloc = {'exercice': exercice, 'en_cours': en_cours, 'cumul_centimes': cumul,
                'plafond_centimes': None if en_cours else SEUIL_DROITS_EXERCICE_ANTERIEUR_CENTIMES,
                'alerte_faites': (not en_cours) and alerte_faites_simple(omissions, exercice),
                'annulees': len(lignes) - len(visibles),
                'lignes': [{'omission': o, 'decision': decider(saisie_depuis_ligne(o), ctx, aujourdhui)} for o in visibles]}
        total += sum(o['tva_centimes'] for o in visibles if o['statut'] == 'a_faire')
        blocs.append(bloc)
    return {'a_faire_centimes': total, 'blocs': blocs}
