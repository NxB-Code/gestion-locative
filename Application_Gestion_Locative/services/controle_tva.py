"""Documentation retirée de la version publique."""
from dataclasses import dataclass, field
from datetime import date, timedelta

MOIS = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre',
        'décembre')

PERIODICITE_MENSUELLE = 'mensuelle'
PERIODICITE_TRIMESTRIELLE = 'trimestrielle'
PERIODICITE_ANNUELLE = 'annuelle'

def _d(iso):
    return date.fromisoformat(iso)

def _fin_de_mois(annee, mois):
    return (date(annee + (mois == 12), mois % 12 + 1, 1) - timedelta(days=1))

def date_fr(iso):
    return '%s/%s/%s' % (iso[8:10], iso[5:7], iso[:4])

def etiquette_periode(debut, fin):
    """Documentation retirée de la version publique."""
    d, f = _d(debut), _d(fin)
    if d.day == 1 and f == _fin_de_mois(d.year, d.month) and (d.year, d.month) == (f.year, f.month):
        return '%s %d' % (MOIS[d.month - 1], d.year)
    if d.day == 1 and d.month in (1, 4, 7, 10) and f == _fin_de_mois(d.year, d.month + 2) and f.year == d.year:
        return 'T%d %d' % ((d.month - 1) // 3 + 1, d.year)
    return 'du %s au %s' % (date_fr(debut), date_fr(fin))

def _mois_entiers(debut, fin):
    """Documentation retirée de la version publique."""
    d, f = _d(debut), _d(fin)
    if d.day != 1 or f != _fin_de_mois(f.year, f.month) or d > f:
        return None
    mois, (a, m) = [], (d.year, d.month)
    while (a, m) <= (f.year, f.month):
        mois.append((a, m))
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return mois

def etiquette_trou(debut, fin):
    """Documentation retirée de la version publique."""
    mois = _mois_entiers(debut, fin)
    if mois is None:
        return etiquette_periode(debut, fin)
    restants, morceaux = list(mois), []
    while restants:
        a, m = restants[0]
        if m in (1, 4, 7, 10) and restants[:3] == [(a, m), (a, m + 1), (a, m + 2)]:
            morceaux.append('T%d %d' % ((m - 1) // 3 + 1, a))
            restants = restants[3:]
        else:
            morceaux.append('%s %d' % (MOIS[m - 1], a))
            restants = restants[1:]
    return ', '.join(morceaux)

def periodes_attendues(exercice, periodicite):
    """Documentation retirée de la version publique."""
    debut_ex, fin_ex = exercice['date_debut'], exercice['date_fin']
    if periodicite == PERIODICITE_ANNUELLE:
        return [(debut_ex, fin_ex)]
    pas = {PERIODICITE_MENSUELLE: 1, PERIODICITE_TRIMESTRIELLE: 3}.get(periodicite)
    if pas is None:
        return []
    d0 = _d(debut_ex)
    mois_depart = d0.month if pas == 1 else (d0.month - 1) // 3 * 3 + 1
    a, m = d0.year, mois_depart
    periodes = []
    while True:
        debut = date(a, m, 1)
        fin = _fin_de_mois(a, m + pas - 1)
        if fin > _d(fin_ex):
            break
        if fin >= d0:
            periodes.append((debut.isoformat(), fin.isoformat()))
        a, m = (a + 1, m + pas - 12) if m + pas > 12 else (a, m + pas)
    return periodes

def periode_precedente(date_iso, periodicite):
    """Documentation retirée de la version publique."""
    d = _d(date_iso)
    if periodicite == PERIODICITE_MENSUELLE:
        a, m = (d.year - 1, 12) if d.month == 1 else (d.year, d.month - 1)
        return date(a, m, 1).isoformat(), _fin_de_mois(a, m).isoformat()
    if periodicite == PERIODICITE_TRIMESTRIELLE:
        a, m = (d.year - 1, 10) if d.month <= 3 else (d.year, (d.month - 1) // 3 * 3 - 2)
        return date(a, m, 1).isoformat(), _fin_de_mois(a, m + 2).isoformat()
    return None

def dans_exercice(exercice, fin_periode):
    """Documentation retirée de la version publique."""
    return exercice['date_debut'] <= fin_periode <= exercice['date_fin']

def _derniere_par_periode(lignes):
    """Documentation retirée de la version publique."""
    retenues = {}
    for ligne in lignes:
        cle = (ligne.get('id_societe'), ligne['periode_debut'], ligne['periode_fin'])
        if cle not in retenues or ligne['id'] > retenues[cle]['id']:
            retenues[cle] = ligne

    en_vigueur = [l for l in retenues.values() if l.get('annule_id') is None]
    return sorted(en_vigueur, key=lambda l: (l['periode_debut'], l['periode_fin']))

def ca3_en_vigueur(lignes):
    """Documentation retirée de la version publique."""
    return _derniere_par_periode(lignes)

def comptabilisees_en_vigueur(lignes):
    """Documentation retirée de la version publique."""
    return _derniere_par_periode(lignes)

def prelevements_en_vigueur(lignes):
    """Documentation retirée de la version publique."""
    annulees = {l['annule_id'] for l in lignes if l.get('annule_id') is not None}
    return [l for l in lignes if l.get('annule_id') is None and l['id'] not in annulees]

def tva_comptabilisee_centimes(ligne):
    """Documentation retirée de la version publique."""
    return ligne['collectee_centimes'] - ligne['deductible_centimes']

def repli_ligne_27(ca3):
    """Documentation retirée de la version publique."""
    return ca3.get('l25_euros') is None

def repli_non_fiable(ca3):
    """Documentation retirée de la version publique."""
    l16, l23 = ca3.get('tva_collectee_euros'), ca3.get('tva_deductible_euros')
    return bool(repli_ligne_27(ca3) and l16 is not None and l23 is not None
                and l16 - l23 != ca3['net_a_payer_euros'] - ca3['credit_a_reporter_euros'])

def tva_deposee_centimes(ca3):
    """Documentation retirée de la version publique."""
    l25 = ca3.get('l25_euros')
    credit = ca3['credit_a_reporter_euros'] if l25 is None else l25
    return (ca3['net_a_payer_euros'] - credit + ca3['credit_impute_euros']) * 100

def net_a_payer_centimes(ca3):
    """Documentation retirée de la version publique."""
    return ca3['net_a_payer_euros'] * 100

LIGNES_HORS_PERIODE = (('l15_euros', '15', 1), ('l5b_euros', '5B', 1), ('l21_euros', '21', -1), ('l2c_euros', '2C', -1))

def ecart_hors_periode_centimes(ca3):
    """Documentation retirée de la version publique."""
    valeurs = [ca3.get(colonne) for colonne, _nom, _signe in LIGNES_HORS_PERIODE]
    if any(v is None for v in valeurs):
        return None
    return sum(v * signe for v, (_c, _n, signe) in zip(valeurs, LIGNES_HORS_PERIODE)) * 100

def lignes_hors_periode_manquantes(ca3):
    """Documentation retirée de la version publique."""
    return [nom for colonne, nom, _signe in LIGNES_HORS_PERIODE if ca3.get(colonne) is None]

def texte_lignes_manquantes(manquantes):
    """Documentation retirée de la version publique."""
    morceaux = []
    for i, (etiquette, noms) in enumerate(manquantes):
        lignes = 'la ligne %s' % noms[0] if len(noms) == 1 else 'les lignes %s et %s' % (', '.join(noms[:-1]), noms[-1])
        morceaux.append('%s %s %s' % ('à la déclaration de TVA de' if i == 0 else 'à celle de', etiquette, lignes))
    return 'il manque ' + ', '.join(morceaux) if morceaux else ''

def detail_hors_periode(lignes_ca3):
    """Documentation retirée de la version publique."""
    detail = []
    for colonne, nom, _signe in LIGNES_HORS_PERIODE:
        total = sum(c.get(colonne) or 0 for c in lignes_ca3) * 100
        if total:
            detail.append((nom, total))
    return detail

SEUIL_ARRONDI_CENTIMES_PAR_CA3 = 100

def ecart_est_arrondi(valeur, nombre_ca3):
    """Documentation retirée de la version publique."""
    return valeur is not None and valeur != 0 and abs(valeur) < SEUIL_ARRONDI_CENTIMES_PAR_CA3 * nombre_ca3

def ecart_est_explique(valeur, hors_periode, nombre_ca3):
    """Documentation retirée de la version publique."""
    return bool(valeur is not None and valeur != 0 and hors_periode is not None and hors_periode != 0
                and abs(valeur + hors_periode) < SEUIL_ARRONDI_CENTIMES_PAR_CA3 * nombre_ca3)

def ecart(premiere, seconde):
    """Documentation retirée de la version publique."""
    if premiere is None or seconde is None:
        return None
    return premiere - seconde

@dataclass
class Colonne:
    """Documentation retirée de la version publique."""
    valeur: object = None
    motifs: list = field(default_factory=list)

@dataclass
class Ecarts:
    """Documentation retirée de la version publique."""
    comptabilisee_deposee: object = None
    net_prelevee: object = None

def _ecarts(comptabilisee, deposee, net_a_payer, prelevee):
    return Ecarts(ecart(comptabilisee, deposee), ecart(net_a_payer, prelevee))

@dataclass
class Cumul:
    """Documentation retirée de la version publique."""
    comptabilisee: Colonne
    deposee: Colonne
    net_a_payer: Colonne
    prelevee: Colonne
    ecarts: Ecarts
    ca3_manquantes: list = field(default_factory=list)
    avertissements: list = field(default_factory=list)
    mention_periodicite: str = ''
    nombre_ca3: int = 0
    ecart_arrondi: bool = False
    arrondi_non_verifiable: bool = False

    credit_impute_entrant: object = None
    credit_a_reporter_sortant: object = None
    motif_credit_entrant: str = ''
    motif_credit_sortant: str = ''
    ca3_hors_periodicite: list = field(default_factory=list)
    rien_a_prelever: bool = False
    net_prelevee_a_verifier: bool = False

    ecart_explique: bool = False
    explique_non_verifiable: bool = False

    ecart_controle_par_periode: bool = False
    hors_periode: object = None

    hors_periode_manquantes: list = field(default_factory=list)
    texte_hors_periode_manquantes: str = ''
    detail_hors_periode: list = field(default_factory=list)
    nombre_repli_ligne_27: int = 0
    nombre_repli_non_fiable: int = 0
    motifs_repli: list = field(default_factory=list)

    motif_decalage: str = ''
    prelevements_hors_periodicite: list = field(default_factory=list)

@dataclass
class LignePeriode:
    """Documentation retirée de la version publique."""
    debut: str
    fin: str
    etiquette: str
    comptabilisee: object
    deposee: object
    net_a_payer: object
    prelevee: object
    ecarts: Ecarts
    nombre_ca3: int = 0
    ecart_arrondi: bool = False
    hors_periodicite: bool = False
    rien_a_prelever: bool = False
    ecart_explique: bool = False
    hors_periode: object = None
    detail_hors_periode: list = field(default_factory=list)
    repli_ligne_27: bool = False
    repli_non_fiable: bool = False

@dataclass
class ControleExercice:
    exercice: dict
    periodicite: object
    cumul: Cumul
    periodes: list
    f1_calculable: bool
    ecart_rouge: bool = False

def couverture(exercice, periodes):
    """Documentation retirée de la version publique."""
    debut_ex, fin_ex = _d(exercice['date_debut']), _d(exercice['date_fin'])
    triees = sorted(((max(_d(d), debut_ex), _d(f), d, f) for d, f in periodes))
    trous, doublons = [], []
    curseur, precedente = debut_ex, None
    for d, f, d_iso, f_iso in triees:
        if d > curseur:
            trous.append(((curseur).isoformat(), (d - timedelta(days=1)).isoformat()))
        elif d < curseur and precedente is not None:
            doublons.append((precedente, (d_iso, f_iso)))
        if f + timedelta(days=1) > curseur:
            curseur, precedente = f + timedelta(days=1), (d_iso, f_iso)
    if curseur <= fin_ex:
        trous.append((curseur.isoformat(), fin_ex.isoformat()))
    return trous, doublons

def _somme_prelevements(prelevements):
    return sum(p['montant_centimes'] for p in prelevements) if prelevements else None

def _credits_de_l_exercice(exercice, periodicite, ca3, chevauchement):
    """Documentation retirée de la version publique."""
    if not ca3:
        return None, '', None, ''
    if chevauchement:
        motif = 'à corriger : des déclarations de TVA se chevauchent'
        return None, motif, None, motif
    attendues = periodes_attendues(exercice, periodicite)
    if not attendues:
        motif = 'à renseigner : périodicité de la TVA non choisie'
        return None, motif, None, motif
    chrono = sorted(ca3, key=lambda l: (l['periode_debut'], l['periode_fin']))
    saisies = {(l['periode_debut'], l['periode_fin']) for l in ca3}
    premiere, derniere = attendues[0], attendues[-1]
    entrant, motif_entrant = None, ''
    if chrono[0]['periode_debut'] == premiere[0]:
        entrant = chrono[0]['credit_impute_euros'] * 100
    else:

        motif_entrant = 'à renseigner : première période manquante (%s)' % etiquette_periode(*premiere)
    sortant, motif_sortant = None, ''
    if chrono[-1]['periode_fin'] == derniere[1]:
        sortant = chrono[-1]['credit_a_reporter_euros'] * 100
    elif derniere in saisies:
        motif_sortant = 'à corriger : une déclaration de TVA finit après la dernière période attendue (%s)' % etiquette_periode(*derniere)
    else:
        motif_sortant = 'à renseigner : dernière période manquante (%s)' % etiquette_periode(*derniere)
    return entrant, motif_entrant, sortant, motif_sortant

def _cumul(exercice, periodicite, comptabilisees, ca3, prelevements):
    avertissements = []

    motifs = []
    if not comptabilisees:
        compta = Colonne(None, ['Aucune TVA comptabilisée saisie pour cet exercice.'])
    else:
        trous, doublons = couverture(exercice, [(l['periode_debut'], l['periode_fin']) for l in comptabilisees])
        for d, f in trous:
            nom = etiquette_trou(d, f)
            motifs.append('%s manquant%s' % (nom, 's' if ', ' in nom else ''))
        motifs += ['%s et %s se chevauchent' % (etiquette_periode(*a), etiquette_periode(*b)) for a, b in doublons]
        valeur = None if motifs else sum(tva_comptabilisee_centimes(l) for l in comptabilisees)
        compta = Colonne(valeur, motifs)

    manquantes, hors_periodicite, chevauchees = [], [], []
    if not ca3:
        depose = Colonne(None, ['Aucune déclaration de TVA saisie pour cet exercice.'])
        net = Colonne(None, ['Aucune déclaration de TVA saisie pour cet exercice.'])
    else:

        _trous, chevauchees = couverture(exercice, [(l['periode_debut'], l['periode_fin']) for l in ca3])
        if chevauchees:
            motifs_ca3 = ['Déclarations de TVA qui se chevauchent : %s et %s' % (etiquette_periode(*a), etiquette_periode(*b))
                          for a, b in chevauchees]
            depose, net = Colonne(None, list(motifs_ca3)), Colonne(None, list(motifs_ca3))
        else:
            depose = Colonne(sum(tva_deposee_centimes(c) for c in ca3), [])
            net = Colonne(sum(net_a_payer_centimes(c) for c in ca3), [])
    mention = ''
    if periodicite is None:
        mention = ("Périodicité de la TVA à renseigner : les déclarations de TVA manquantes ne peuvent pas être listées. "
                   "Renseignez-la sur la fiche de la société.")
    else:
        saisies = {(c['periode_debut'], c['periode_fin']) for c in ca3}
        manquantes = [(d, f, etiquette_periode(d, f)) for d, f in periodes_attendues(exercice, periodicite)
                      if (d, f) not in saisies]
        if manquantes:
            depose.motifs.append(('Déclaration de TVA manquante : ' if len(manquantes) == 1 else 'Déclarations de TVA manquantes : ')
                                 + ', '.join(m[2] for m in manquantes))

        attendues = set(periodes_attendues(exercice, periodicite))
        hors_periodicite = [(l['periode_debut'], l['periode_fin'], etiquette_periode(l['periode_debut'], l['periode_fin']))
                            for l in ca3 if (l['periode_debut'], l['periode_fin']) not in attendues]
        if hors_periodicite and depose.valeur is not None:
            depose.motifs.append('dont %d déclaration%s de TVA de bornes hors périodicité' % (
                len(hors_periodicite), 's' if len(hors_periodicite) > 1 else ''))

    repli = [c for c in ca3 if repli_ligne_27(c)]
    non_fiables = [c for c in repli if repli_non_fiable(c)]

    motifs_repli = []
    if repli and depose.valeur is not None:
        motifs_repli.append('dont %d déclaration%s de TVA sans ligne 25 : rectifiez-%s pour saisir les lignes 25, 26 et AA' % (
            len(repli), 's' if len(repli) > 1 else '', 'la' if len(repli) == 1 else 'les'))
        if non_fiables:
            motifs_repli.append('dont %d déclaration%s de TVA sans ligne 25 non fiable%s : rectifiez la pièce' % (
                len(non_fiables), 's' if len(non_fiables) > 1 else '', 's' if len(non_fiables) > 1 else ''))

    rien_a_prelever = bool(periodicite is not None and not prelevements and ca3 and not manquantes
                           and all(c['net_a_payer_euros'] == 0 for c in ca3))
    if rien_a_prelever:
        prelevee = Colonne(0, ['Rien à prélever : le net à payer des déclarations de TVA de cet exercice est nul.'])
    else:
        prelevee = Colonne(_somme_prelevements(prelevements),
                           [] if prelevements else ['Aucun prélèvement rattaché à une période de cet exercice.'])

    for ligne, genre in ([(l, 'La TVA comptabilisée') for l in comptabilisees] + [(l, 'La déclaration de TVA') for l in ca3]
                         + [(l, 'Le prélèvement') for l in prelevements]):
        if ligne['periode_debut'] < exercice['date_debut']:
            avertissements.append('%s de %s commence avant l\'exercice (période à cheval).' % (
                genre, etiquette_periode(ligne['periode_debut'], ligne['periode_fin'])))
    ecarts = _ecarts(compta.valeur, depose.valeur, net.valeur, prelevee.valeur)

    motif_decalage = ''
    attendues_liste = periodes_attendues(exercice, periodicite) if periodicite is not None else []
    if (attendues_liste and ecarts.comptabilisee_deposee is not None
            and (attendues_liste[0][0] != exercice['date_debut'] or attendues_liste[-1][1] != exercice['date_fin'])):
        ecarts = Ecarts(None, ecarts.net_prelevee)
        motif_decalage = ("exercice décalé sur les périodes de TVA : la déposée couvre du %s au %s, la comptabilisée du %s au %s ; "
                          "comparez période par période" % (date_fr(attendues_liste[0][0]), date_fr(attendues_liste[-1][1]),
                                                            date_fr(exercice['date_debut']), date_fr(exercice['date_fin'])))

    prelevements_hors = [(p['periode_debut'], p['periode_fin'], etiquette_periode(p['periode_debut'], p['periode_fin']), p['id'])
                         for p in sorted(prelevements, key=lambda p: (p['periode_debut'], p['periode_fin'], p['id']))
                         if periodicite is not None and (p['periode_debut'], p['periode_fin']) not in attendues_liste]

    hors_par_ca3 = [ecart_hors_periode_centimes(c) for c in ca3]
    hors_periode_exercice = None if not ca3 or any(e is None for e in hors_par_ca3) else sum(hors_par_ca3)
    entrant, motif_entrant, sortant, motif_sortant = _credits_de_l_exercice(exercice, periodicite, ca3, bool(chevauchees))
    manquantes_hors_periode = [(etiquette_periode(c['periode_debut'], c['periode_fin']), lignes_hors_periode_manquantes(c))
                               for c in sorted(ca3, key=lambda l: (l['periode_debut'], l['periode_fin']))
                               if lignes_hors_periode_manquantes(c)]
    return Cumul(hors_periode_manquantes=manquantes_hors_periode,
                 texte_hors_periode_manquantes=texte_lignes_manquantes(manquantes_hors_periode),
                 comptabilisee=compta, deposee=depose, net_a_payer=net, prelevee=prelevee, ecarts=ecarts,
                 ca3_manquantes=manquantes, avertissements=avertissements, mention_periodicite=mention,
                 nombre_ca3=len(ca3), ecart_arrondi=ecart_est_arrondi(ecarts.comptabilisee_deposee, len(ca3)),
                 credit_impute_entrant=entrant, credit_a_reporter_sortant=sortant, motif_credit_entrant=motif_entrant,
                 motif_credit_sortant=motif_sortant, ca3_hors_periodicite=hors_periodicite, rien_a_prelever=rien_a_prelever,
                 net_prelevee_a_verifier=periodicite is None and ecarts.net_prelevee == 0,
                 ecart_explique=ecart_est_explique(ecarts.comptabilisee_deposee, hors_periode_exercice, len(ca3)),
                 hors_periode=hors_periode_exercice, detail_hors_periode=detail_hors_periode(ca3),
                 nombre_repli_ligne_27=len(repli), nombre_repli_non_fiable=len(non_fiables), motifs_repli=motifs_repli,
                 motif_decalage=motif_decalage, prelevements_hors_periodicite=prelevements_hors)

def _periodes_f1(exercice, periodicite, comptabilisees, ca3, prelevements=()):
    """Documentation retirée de la version publique."""
    bornes_ca3 = {(l['periode_debut'], l['periode_fin']) for l in ca3}
    bornes_prelevements = {(l['periode_debut'], l['periode_fin']) for l in prelevements}
    if periodicite is not None:
        attendues = periodes_attendues(exercice, periodicite)
        lignes = [(d, f, False) for d, f in attendues] + [(d, f, True) for d, f in (bornes_ca3 | bornes_prelevements) - set(attendues)]
        return sorted(lignes)
    bornes = {(l['periode_debut'], l['periode_fin']) for l in comptabilisees} | bornes_ca3 | bornes_prelevements
    return [(d, f, False) for d, f in sorted(bornes)]

def controle_exercice(exercice, periodicite, comptabilisees, ca3, prelevements):
    """Documentation retirée de la version publique."""
    compta = [l for l in comptabilisees_en_vigueur(comptabilisees) if dans_exercice(exercice, l['periode_fin'])]
    deposees = [l for l in ca3_en_vigueur(ca3) if dans_exercice(exercice, l['periode_fin'])]
    prelevs = [l for l in prelevements_en_vigueur(prelevements) if dans_exercice(exercice, l['periode_fin'])]
    cumul = _cumul(exercice, periodicite, compta, deposees, prelevs)
    _trous, chevauchees = couverture(exercice, [(l['periode_debut'], l['periode_fin']) for l in deposees])
    en_chevauchement = {borne for paire in chevauchees for borne in paire}
    lignes = []
    for debut, fin, hors in _periodes_f1(exercice, periodicite, compta, deposees, prelevs):
        c = next((l for l in compta if (l['periode_debut'], l['periode_fin']) == (debut, fin)), None)
        d = next((l for l in deposees if (l['periode_debut'], l['periode_fin']) == (debut, fin)), None)
        p = [l for l in prelevs if (l['periode_debut'], l['periode_fin']) == (debut, fin)]
        if (debut, fin) in en_chevauchement:
            d = None
        compta_p = tva_comptabilisee_centimes(c) if c else None
        deposee_p = tva_deposee_centimes(d) if d else None
        net_p = net_a_payer_centimes(d) if d else None
        prelevee_p = _somme_prelevements(p)
        rien = prelevee_p is None and d is not None and d['net_a_payer_euros'] == 0
        if rien:
            prelevee_p = 0
        ecarts = _ecarts(compta_p, deposee_p, net_p, prelevee_p)
        arrondi = ecart_est_arrondi(ecarts.comptabilisee_deposee, 1 if d else 0)
        hors_p = ecart_hors_periode_centimes(d) if d else None

        explique = (not arrondi) and ecart_est_explique(ecarts.comptabilisee_deposee, hors_p, 1 if d else 0)
        lignes.append(LignePeriode(
            debut, fin, etiquette_periode(debut, fin), compta_p, deposee_p, net_p, prelevee_p, ecarts,
            nombre_ca3=1 if d else 0, ecart_arrondi=arrondi, hors_periodicite=hors, rien_a_prelever=rien,
            ecart_explique=explique, hors_periode=hors_p, detail_hors_periode=detail_hors_periode([d]) if d else [],
            repli_ligne_27=bool(d and repli_ligne_27(d)), repli_non_fiable=bool(d and repli_non_fiable(d))))
    f1_calculable = any(l.comptabilisee is not None for l in lignes)

    une_periode_rouge = any(l.ecarts.comptabilisee_deposee not in (None, 0) and not l.ecart_arrondi and not l.ecart_explique
                            for l in lignes)
    verifiable = bool(deposees) and all(
        any(l.ecarts.comptabilisee_deposee is not None and (l.debut, l.fin) == (c['periode_debut'], c['periode_fin'])
            for l in lignes)
        for c in deposees)

    verifiable = verifiable and all(
        any(l.ecarts.comptabilisee_deposee is not None and (l.debut, l.fin) == (c['periode_debut'], c['periode_fin'])
            for l in lignes)
        for c in compta)

    if une_periode_rouge:
        cumul.ecart_arrondi = False
        cumul.ecart_explique = False
    else:
        if any(l.ecart_explique for l in lignes):
            if cumul.ecart_explique:
                cumul.ecart_arrondi = False
        elif cumul.ecart_arrondi:
            cumul.ecart_explique = False
        if not verifiable:
            cumul.arrondi_non_verifiable = cumul.ecart_arrondi

            cumul.explique_non_verifiable = cumul.ecart_explique
    c_d = cumul.ecarts.comptabilisee_deposee

    if (verifiable and not une_periode_rouge and c_d not in (None, 0)
            and not cumul.ecart_arrondi and not cumul.ecart_explique):
        cumul.ecart_controle_par_periode = True
    ecart_rouge = (any(l.ecarts.comptabilisee_deposee not in (None, 0) and not l.ecart_arrondi and not l.ecart_explique
                       for l in lignes)
                   or (c_d not in (None, 0) and not cumul.ecart_arrondi and not cumul.ecart_explique
                       and not cumul.ecart_controle_par_periode))
    return ControleExercice(exercice, periodicite, cumul, lignes, f1_calculable, ecart_rouge)
