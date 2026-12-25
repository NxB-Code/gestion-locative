"""Documentation retirée de la version publique."""
from types import MappingProxyType

from db.fiscal.liasse import annexes_is, case_fr
from db.fiscal.liasse.declaration_2065 import (
    CASES_IDENTIFICATION, CASES_SAISIES_SANS_CLOTURE_N_1, FORMULAIRES_ASSEMBLES, VARIANTE_REGIME_SIMPLIFIE, VARIANTE_STOCK_RECALCULE, VARIANTE_TAUX_15,
    VARIANTE_TAUX_25, VARIANTES_2065,
)
from db.fiscal.liasse.liasse_is import (
    DONT_NUL, DONT_NUL_RESULTAT, VARIANTE_ARRONDI_SOMME, VARIANTES_BILAN, VARIANTES_CONNUES,
)
from db.fiscal.liasse.moteur import A_SERVIR, INCERTAIN, SERVI, VIDE, ZERO
from services.refus_metier import RefusMetier

FORMULAIRE_TETE = FORMULAIRES_ASSEMBLES[-1]
CHOIX_TOUT = 'tout'
ETAT_ABSENTE = 'absente'
CODE_INTERNE = 'code interne du logiciel'
RAISON_A_SERVIR = 'donnée à fournir'
TEXTE_NON_CALCULEE = 'non calculée'
TEXTE_A_SERVIR = 'à renseigner'
TEXTE_SANS_VALEUR = '—'
TEXTE_SANS_OBJET = 'sans objet'
TEXTE_NON_VERIFIABLE = 'non vérifiable'
MENTION_COMPAREE = "comparée au calcul sans la variante appliquée d'office"
TEXTE_NON_MESURABLE = 'Effet non mesurable : des cases sont encore à renseigner.'
TEXTE_SANS_EFFET = 'sans effet sur cet exercice'
MENTION_DEUX_COTES_A_VERIFIER = "valeur à vérifier des deux côtés"

COLONNES_RELEVE = ('recu', 'ecart', 'controle')
PHRASE_SANS_RELEVE = "Aucun relevé de liasse saisi pour cet exercice."
PHRASE_CONTROLE_IMPOSSIBLE = "Le contrôle du relevé de liasse ne peut pas être affiché dans ce tableau."
PHRASE_UNE_CASE_SANS_LIGNE = "1 case du relevé n'a pas de ligne dans ce tableau."
PHRASE_CASES_SANS_LIGNE = "{nombre} cases du relevé n'ont pas de ligne dans ce tableau."
MOINS = '−'
CLASSE_LIGNE_A_REVOIR = 'table-warning'
ETATS_A_REVOIR = (A_SERVIR, INCERTAIN, ETAT_ABSENTE)
ETATS_NON_COMPARES = (A_SERVIR, INCERTAIN)

ETATS_CASE = MappingProxyType({
    SERVI: ('Servi', 'text-bg-success'),
    ZERO: ('Zéro', 'text-bg-light'),
    VIDE: ('Sans objet', 'text-bg-light'),
    A_SERVIR: ('À renseigner', 'text-bg-warning'),
    INCERTAIN: ('À vérifier', 'text-bg-danger'),
    ETAT_ABSENTE: ('Non calculée', 'text-bg-danger'),
})
DEGRES_MONTRES = MappingProxyType({
    'certain': ('Certain', 'text-bg-light'),
    'probable': ('Probable', 'text-bg-info'),
    'incertain': ('Incertain', 'text-bg-warning'),
    'a_verifier': ('À vérifier', 'text-bg-warning'),
})
STATUTS_FLUX = MappingProxyType({
    'egal': ('Égal', 'text-bg-success'),
    'arrondi': ('Arrondi', 'text-bg-info'),
    'a_expliquer': ('À expliquer', 'text-bg-warning'),
    'non_comparable': ('Non comparable', 'text-bg-secondary'),
})
SOURCES_K4 = MappingProxyType({
    'complement': ('K4 saisi', 'text-bg-light'),
    'dis1_reference': ('K4 du suivi des déficits', 'text-bg-info'),
    'dis1_ancienne': ('K4 recalculé, à vérifier', 'text-bg-warning'),
    'absent': ('K4 à renseigner', 'text-bg-warning'),
})
ETAT_APPLIQUEE, ETAT_SIGNALEE, ETAT_NON_CHIFFREE, ETAT_CHIFFREE = 'appliquee', 'signalee', 'non_chiffree', 'chiffree'
ETATS_VARIANTE = MappingProxyType({
    ETAT_APPLIQUEE: ("Appliquée d'office", 'text-bg-warning'),
    ETAT_SIGNALEE: ('Signalée, non calculée', 'text-bg-secondary'),
    ETAT_NON_CHIFFREE: ('Non chiffrée : donnée non fournie', 'text-bg-secondary'),
    ETAT_CHIFFREE: ('Chiffrée à part', 'text-bg-light'),
})
DICTIONNAIRES = MappingProxyType({'etats': ETATS_CASE, 'degres': DEGRES_MONTRES, 'statuts_flux': STATUTS_FLUX, 'sources_k4': SOURCES_K4,
                                    'etats_variante': ETATS_VARIANTE})

TUILES = (('2053', 'HN', 'N', 'Résultat comptable'), ('2058-A', 'XN', 'N', 'Bénéfice fiscal'),
          ('2058-A', 'XO', 'N', 'Déficit fiscal'), ('2058-B', 'YK', 'N', 'Déficits restant à reporter'))
CLES_CONTROLES = ('bilan', 'resultat', 'fiscal', 'immobilisations', 'provisions', 'echeances', 'crl')

VARIANTES_FISCALES = tuple(v for v in VARIANTES_CONNUES if v not in VARIANTES_BILAN + VARIANTES_2065)
VARIANTES_DU_DEFAUT_SANS_STOCK = VARIANTES_FISCALES + (VARIANTE_ARRONDI_SOMME,)
VARIANTES_DE_TAUX = (VARIANTE_TAUX_15, VARIANTE_TAUX_25)

def _dans(dictionnaire, cle, nature):
    """Documentation retirée de la version publique."""
    if cle not in dictionnaire:
        raise ValueError(f"{nature} inconnu : {cle!r} (échec fermé, jamais rendu « gris »)")
    return dictionnaire[cle]

def montant_hors_case(euros, absent=TEXTE_A_SERVIR):
    """Documentation retirée de la version publique."""
    if euros is None:
        return {'centimes': None, 'absent': absent}
    if isinstance(euros, bool) or not isinstance(euros, int):
        raise TypeError(f"un montant en euros entiers est attendu, reçu {euros!r}")
    return {'centimes': euros * 100, 'absent': absent}

def _montant_en_centimes(centimes, absent):
    """Documentation retirée de la version publique."""
    if centimes is not None and (isinstance(centimes, bool) or not isinstance(centimes, int)):
        raise TypeError(f"un montant en centimes entiers est attendu, reçu {centimes!r}")
    return {'centimes': centimes, 'absent': absent}

def _valeur(resultat_case, est_nombre, texte=None):
    """Documentation retirée de la version publique."""
    if resultat_case is None:
        return TEXTE_NON_CALCULEE
    if est_nombre and resultat_case.etat in (SERVI, ZERO):
        return texte if texte and resultat_case.etat == SERVI else str(resultat_case.valeur_euros)
    return case_fr(resultat_case)

def _compter(lignes):
    compte = {etat: 0 for etat in ETATS_CASE}
    for ligne in lignes:
        compte[ligne['etat']] += 1
    return compte

def _ligne(form, ligne_table, liasse):
    """Documentation retirée de la version publique."""
    cle = (form, ligne_table.case, ligne_table.colonne)
    case_liasse = liasse.cases.get(cle)
    resultat_case = None if case_liasse is None else case_liasse.resultat
    est_nombre = (form, ligne_table.case) in liasse.nombres
    texte = liasse.textes.get(ligne_table.case) if form == FORMULAIRE_TETE and ligne_table.case in CASES_IDENTIFICATION else None
    if case_liasse is None:
        etat, degre, reserves, regle, raison = ETAT_ABSENTE, None, (), ligne_table.regle, ''
    else:
        etat, degre, reserves, regle = case_liasse.etat, case_liasse.degre, tuple(case_liasse.reserves), resultat_case.regle
        raison = ' ; '.join(case_liasse.avertissements) or (RAISON_A_SERVIR if etat == A_SERVIR else '')
        _dans(DEGRES_MONTRES, degre, 'degré montré')
    etat_affiche = _dans(ETATS_CASE, etat, 'état de case')
    return {
        'form': form, 'case': ligne_table.case, 'colonne': ligne_table.colonne, 'libelle': ligne_table.libelle,
        'case_liasse': case_liasse, 'resultat_case': resultat_case, 'est_nombre': est_nombre, 'texte': texte,
        'code_interne': CODE_INTERNE in ligne_table.source, 'raison': raison, 'etat': etat, 'degre': degre, 'reserves': reserves,
        'regle': regle, 'valeur': _valeur(resultat_case, est_nombre, texte), 'etat_affiche': etat_affiche,
        'degre_affiche': None if degre is None else DEGRES_MONTRES[degre],
        'classe_ligne': CLASSE_LIGNE_A_REVOIR if etat in ETATS_A_REVOIR else '',
    }

def _tuile(form, case, colonne, libelle, liasse):
    case_liasse = liasse.cases.get((form, case, colonne))
    if case_liasse is None:
        return None
    etat_affiche = _dans(ETATS_CASE, case_liasse.etat, 'état de case')
    return {'form': form, 'case': case, 'colonne': colonne, 'libelle': libelle, 'case_liasse': case_liasse,
            'resultat_case': case_liasse.resultat, 'etat': case_liasse.etat, 'etat_affiche': etat_affiche,
            'valeur': _valeur(case_liasse.resultat, (form, case) in liasse.nombres)}

def _cote(cle, nombres, cases):
    """Documentation retirée de la version publique."""
    case_liasse = cases.get(cle)
    return _valeur(None if case_liasse is None else case_liasse.resultat, (cle[0], cle[1]) in nombres)

def _ligne_d_ecart(cle, liasse, variante):
    form, case, colonne = cle
    gauche = _cote(cle, liasse.nombres, liasse.cases)
    droite = _cote(cle, liasse.nombres, variante.cases)
    nom = f"{form} {case}" if colonne == 'N' else f"{form} {case} ({colonne})"

    mention = MENTION_DEUX_COTES_A_VERIFIER if gauche == droite and gauche.startswith('à vérifier') else ''
    texte = f"{nom} : {gauche} → {droite}" + (f" ({mention})" if mention else '')
    return {'form': form, 'case': case, 'colonne': colonne, 'gauche': gauche, 'droite': droite, 'mention': mention, 'texte': texte}

def _ecart_de_stock(liasse):
    """Documentation retirée de la version publique."""
    brut = dict(liasse.controles['fiscal']['ecart-stock'])
    if not brut.get('verifiable'):
        return {**brut, 'verifiable': False, 'libelle': TEXTE_NON_VERIFIABLE}
    return {**brut, 'libelle': 'vérifiable', 'depose': montant_hors_case(brut['depose_euros'], TEXTE_SANS_VALEUR),
            'recalcule': montant_hors_case(brut['recalcule_euros'], TEXTE_SANS_VALEUR),
            'ecart': montant_hors_case(brut['ecart_euros'], TEXTE_SANS_VALEUR)}

def _etat_variante(identifiant, variante):
    """Documentation retirée de la version publique."""
    if variante.active:
        return ETAT_APPLIQUEE
    if identifiant == VARIANTE_REGIME_SIMPLIFIE:
        return ETAT_SIGNALEE
    if not variante.cases:
        return ETAT_NON_CHIFFREE
    return ETAT_CHIFFREE

def _phrase_non_comparees(m):
    return "1 case encore à renseigner n'est pas comparée." if m == 1 else f"{m} cases encore à renseigner ne sont pas comparées."

def _phrase_aucun_ecart(n):
    return "Aucun écart sur la case mesurée." if n == 1 else f"Aucun écart sur les {n} cases mesurées."

def _dire_la_mesure(carte, variante, liasse):
    """Documentation retirée de la version publique."""
    a_servir_des_deux_cotes = [cle for cle, c in variante.cases.items()
                               if c.valeur_euros is None and c.etat in ETATS_NON_COMPARES and cle in liasse.cases
                               and liasse.cases[cle].valeur_euros is None and liasse.cases[cle].etat == c.etat]
    n = sum(1 for cle in variante.cases if cle not in a_servir_des_deux_cotes)
    m = len(a_servir_des_deux_cotes) + (1 if carte['impot'] is not None and carte['impot']['centimes'] is None else 0)
    carte['n'], carte['m'] = n, m
    if n == 0:
        carte['non_mesurable'] = TEXTE_NON_MESURABLE
    elif m == 0:
        carte['sans_effet'] = not carte['ecarts']
        carte['texte_sans_effet'] = TEXTE_SANS_EFFET if carte['sans_effet'] else ''
    else:
        carte['texte_partiel'] = ('' if carte['ecarts'] else _phrase_aucun_ecart(n) + ' ') + _phrase_non_comparees(m)

def _variantes(liasse):
    etats = {identifiant: _etat_variante(identifiant, liasse.variantes[identifiant]) for identifiant in sorted(liasse.variantes)}

    une_appliquee = etats[VARIANTE_STOCK_RECALCULE] == ETAT_APPLIQUEE
    ecart_stock = _ecart_de_stock(liasse)
    sortie = []
    for identifiant, etat in etats.items():
        variante = liasse.variantes[identifiant]
        carte = {'identifiant': identifiant, 'etat': etat, 'etat_affiche': _dans(ETATS_VARIANTE, etat, 'état de variante'),
                 'ecarts': [], 'nombre_ecarts': None, 'sans_effet': False, 'non_mesurable': '', 'mention': '', 'impot': None,
                 'ecart_stock': None, 'n': None, 'm': None, 'texte_partiel': '', 'texte_sans_effet': ''}
        if identifiant in VARIANTES_DE_TAUX:
            carte['impot'] = montant_hors_case(liasse.is_information['variantes'][identifiant], TEXTE_A_SERVIR)
        if etat == ETAT_CHIFFREE:
            carte['nombre_ecarts'] = len(variante.ecarts)
            if une_appliquee and identifiant in VARIANTES_DU_DEFAUT_SANS_STOCK:

                carte['mention'] = MENTION_COMPAREE
            else:
                carte['ecarts'] = [_ligne_d_ecart(cle, liasse, variante) for cle in sorted(variante.ecarts)]
                _dire_la_mesure(carte, variante, liasse)
        if identifiant == VARIANTE_STOCK_RECALCULE:
            carte['ecart_stock'] = ecart_stock
        sortie.append(carte)
    return sortie

def _impot(liasse):
    info = liasse.is_information
    if info['etat'] == A_SERVIR:
        total = reduit = normal = montant_hors_case(None, TEXTE_A_SERVIR)
    else:
        total = montant_hors_case(info['valeur_euros'], TEXTE_A_SERVIR)
        reduit = montant_hors_case(info['reduit_euros'], TEXTE_A_SERVIR)
        normal = montant_hors_case(info['normal_euros'], TEXTE_A_SERVIR)
    xn = liasse.cases.get(('2058-A', 'XN', 'N'))
    return {'etat': info['etat'], 'reglage': info['reglage'], 'exclusions': tuple(info['exclusions']),
            'total': total, 'reduit': reduit, 'normal': normal,
            'xn_a_verifier': xn is not None and xn.etat == INCERTAIN}

def _flux(comparaison):
    sortie = []
    for ligne in comparaison:
        affiche = _dans(STATUTS_FLUX, ligne['statut'], 'statut du flux')
        sortie.append({**ligne, 'synthese': _montant_en_centimes(ligne['flux_centimes'], TEXTE_SANS_VALEUR),
                       'liasse': montant_hors_case(ligne['liasse_euros'], TEXTE_SANS_VALEUR),
                       'ecart': _montant_en_centimes(ligne['ecart_centimes'], TEXTE_SANS_VALEUR), 'statut_affiche': affiche})
    return sortie

def _controles(liasse):
    manquantes = [cle for cle in CLES_CONTROLES if cle not in liasse.controles]
    if manquantes or set(liasse.controles) != set(CLES_CONTROLES):
        raise ValueError(f"contrôles : les sept clés du cœur sont attendues, reçu {sorted(liasse.controles)}")
    modules = {}
    for cle in CLES_CONTROLES:
        valeur = liasse.controles[cle]
        entree = {'module': cle, 'nombre': 0 if valeur is None else len(valeur)}
        if cle == 'crl':
            entree['valeurs'] = TEXTE_SANS_OBJET if valeur is None else valeur
        modules[cle] = entree
    return {'modules': modules, 'ecart_stock': _ecart_de_stock(liasse)}

def _dedoublonner(textes):
    vus, sortie = set(), []
    for texte in textes:
        if texte not in vus:
            vus.add(texte)
            sortie.append(texte)
    return sortie

def _ecart_signe_fr(controle):
    """Documentation retirée de la version publique."""
    ecart = controle.ecart_centimes
    if ecart is None:
        return TEXTE_SANS_VALEUR
    signe = MOINS if ecart < 0 else ('+' if ecart > 0 else '')
    if controle.genre == 'nombre':
        return f"{signe}{abs(ecart):,}".replace(',', ' ')
    euros, reste = divmod(abs(ecart), 100)
    return f"{signe}{euros:,}".replace(',', ' ') + f",{reste:02d} €"

def _cellules_releve(cle, controle, textes_etat, textes_recu):
    """Documentation retirée de la version publique."""
    ligne = controle.lignes.get(cle)
    if ligne is None:
        return {'recu': TEXTE_SANS_VALEUR, 'ecart': TEXTE_SANS_VALEUR, 'etat': '', 'texte': TEXTE_SANS_VALEUR}
    if cle not in textes_etat or cle not in textes_recu:
        raise ValueError(f"texte d'état ou de reçu manquant pour la case {cle!r} (échec fermé)")
    return {'recu': textes_recu[cle], 'ecart': _ecart_signe_fr(ligne), 'etat': ligne.etat, 'texte': textes_etat[cle]}

def _phrase_sans_ligne(nombre):
    if nombre == 0:
        return ''
    return PHRASE_UNE_CASE_SANS_LIGNE if nombre == 1 else PHRASE_CASES_SANS_LIGNE.format(nombre=nombre)

def _releve_de_l_ecran(controle, textes_etat, textes_recu, par_form, echec):
    """Documentation retirée de la version publique."""
    rien = {'etat': 'echec' if echec else 'sans', 'phrase': PHRASE_CONTROLE_IMPOSSIBLE if echec else PHRASE_SANS_RELEVE,
            'sans_ligne': 0, 'phrase_sans_ligne': ''}
    if echec or controle is None or not controle.avec_releve:
        return rien, ()
    textes_etat, textes_recu = textes_etat or {}, textes_recu or {}
    placees = {(f, ligne['case'], ligne['colonne']) for f, lignes in par_form.items() for ligne in lignes}
    for f, lignes in par_form.items():
        for ligne in lignes:
            ligne['releve'] = _cellules_releve((f, ligne['case'], ligne['colonne']), controle, textes_etat, textes_recu)
    sans_ligne = len(controle.sans_case) + sum(1 for cle, c in controle.lignes.items() if c.recu is not None and cle not in placees)
    return {'etat': 'avec', 'phrase': '', 'sans_ligne': sans_ligne, 'phrase_sans_ligne': _phrase_sans_ligne(sans_ligne)}, COLONNES_RELEVE

def presenter(calcul, tables, formulaire, comparaison, controle=None, textes_etat=None, echec_controle=False, textes_recu=None):
    """Documentation retirée de la version publique."""
    liasse = calcul.resultat
    ordre = (FORMULAIRE_TETE,) + tuple(f for f in FORMULAIRES_ASSEMBLES if f != FORMULAIRE_TETE)
    choisi = formulaire if formulaire in ordre else (None if formulaire == CHOIX_TOUT else FORMULAIRE_TETE)
    par_form = {f: [_ligne(f, ligne_table, liasse) for ligne_table in tables[f].lignes] for f in ordre}
    orphelines = sorted(cle for cle in liasse.cases if cle[0] in par_form and (cle[1], cle[2]) not in tables[cle[0]])
    k4_affiche = _dans(SOURCES_K4, calcul.k4_source, 'source du K4')
    releve, colonnes = _releve_de_l_ecran(controle, textes_etat, textes_recu, par_form, echec_controle)
    tuiles = [t for t in (_tuile(f, c, col, lib, liasse) for f, c, col, lib in TUILES) if t is not None]
    return {
        'entete': {'debut': liasse.debut, 'fin': liasse.fin, 'debut_fr': _fr(liasse.debut), 'fin_fr': _fr(liasse.fin),
                   'millesime': liasse.millesime, 'statut_depot': liasse.statut_depot, 'capital_libere': calcul.entrees.capital_libere,
                   'k4_source': calcul.k4_source, 'k4': k4_affiche, 'textes': dict(liasse.textes)},
        'tuiles': tuiles,
        'onglets': [{'form': f, 'actif': f == choisi, 'compte': _compter(par_form[f])} for f in ordre],
        'formulaires': [{'form': f, 'lignes': par_form[f]} for f in ordre if choisi is None or f == choisi],
        'orphelines': orphelines,
        'impot': _impot(liasse),
        'variantes': _variantes(liasse),
        'comparaison': _flux(comparaison),
        'controles': _controles(liasse),
        'avertissements': _dedoublonner(tuple(calcul.avertissements) + tuple(liasse.avertissements)),
        'non_produits': sorted(liasse.non_produits.items()),
        'colonnes_optionnelles': colonnes,
        'releve': releve,
        'dictionnaires': DICTIONNAIRES,
    }

def _fr(iso):
    """Documentation retirée de la version publique."""
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"

MODE_COMPLEMENT = 'complement'
COLONNE_SAISIE = 'N'
PREFIXE_LIGNE_DE_TRAVAIL = 'R-'
PREFIXE_CHAMP = 'c__'
MESSAGE_MONTANT = "Montant illisible pour {form} {case}."
MESSAGE_NOMBRE = "Nombre entier attendu pour {form} {case}."
CHIFFRES = frozenset('0123456789')
ESPACE_INSECABLE = chr(160)
ESPACE_FINE_INSECABLE = chr(8239)
MAX_CHIFFRES = 15

class SaisieIllisible(RefusMetier):
    """Documentation retirée de la version publique."""

def nom_du_champ(form, case):
    return f"{PREFIXE_CHAMP}{form}__{case}"

def _cases_acceptees_hors_mode_complement(tables):
    """Documentation retirée de la version publique."""
    cles = {}
    for form, case in tuple(DONT_NUL) + tuple(DONT_NUL_RESULTAT):
        if form in tables:
            cles[(form, case)] = COLONNE_SAISIE
    if '2054' in tables and '2055' in tables:
        for cle in annexes_is._structure(tables)['dont_nul']:
            cles[cle] = COLONNE_SAISIE
    if '2056' in tables:
        provisions = annexes_is._structure_provisions(tables['2056'])
        for cle, (_mere, colonne) in provisions['dont_nul'].items():
            cles[cle] = colonne
        for cle in provisions['complements']:
            cles[cle] = None
    return {cle: colonne for cle, colonne in cles.items() if cle[0] in tables}

def cases_saisissables(tables, injectees, nombres):
    """Documentation retirée de la version publique."""
    ordre = (FORMULAIRE_TETE,) + tuple(f for f in FORMULAIRES_ASSEMBLES if f != FORMULAIRE_TETE)
    acceptees = _cases_acceptees_hors_mode_complement(tables)

    sans_cloture = CASES_SAISIES_SANS_CLOTURE_N_1 if getattr(nombres, 'sans_cloture_n_1', False) else {}
    offertes = []
    for form in ordre:
        if form not in tables:
            continue
        en_saisie = set(sans_cloture.get(form, ()))
        if form == '2057':
            en_saisie |= {(case, 'N') for case in getattr(nombres, 'immo_fin_a_saisir', ())}
        calculees = annexes_is.cases_calculees_hors_saisie(injectees.get(form, ()), en_saisie)
        deja = set()
        for ligne in tables[form].lignes:
            if ligne.case in calculees or ligne.case in deja:
                continue
            en_mode = ligne.mode == MODE_COMPLEMENT and ligne.colonne == COLONNE_SAISIE
            colonne = acceptees.get((form, ligne.case), '')
            if en_mode or colonne is None or colonne == ligne.colonne or (ligne.case, ligne.colonne) in en_saisie:
                deja.add(ligne.case)
                offertes.append({'form': form, 'case': ligne.case, 'libelle': ligne.libelle, 'est_nombre': (form, ligne.case) in nombres,
                                 'ligne_de_travail': ligne.case.startswith(PREFIXE_LIGNE_DE_TRAVAIL)})
    return offertes

def valeur_de_champ(case, valeur):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return ''
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise TypeError(f"un entier ou rien est attendu, reçu {valeur!r}")
    if case['est_nombre'] or valeur == 0:
        return str(valeur)
    euros, centimes = divmod(abs(valeur), 100)
    return ('-' if valeur < 0 else '') + f"{euros:,}".replace(',', ' ') + f",{centimes:02d}"

def _montant_en_centimes_exacts(texte):
    """Documentation retirée de la version publique."""
    negatif = texte.startswith('-')
    corps = texte[1:] if negatif else texte
    separateurs = corps.count(',') + corps.count('.')
    if separateurs > 1:
        return None
    entiers, decimales = corps.replace(',', '.').partition('.')[::2]
    if separateurs == 0 and decimales:
        return None
    if separateurs == 1 and not 1 <= len(decimales) <= 2:
        return None
    groupes = entiers.replace(ESPACE_INSECABLE, ' ').replace(ESPACE_FINE_INSECABLE, ' ').split(' ')
    if len(groupes) > 1 and not (1 <= len(groupes[0]) <= 3 and all(len(g) == 3 for g in groupes[1:])):
        return None
    if not all(g and set(g) <= CHIFFRES for g in groupes) or not set(decimales) <= CHIFFRES:
        return None
    if len(''.join(groupes)) > MAX_CHIFFRES:
        return None
    centimes = int(''.join(groupes) + decimales.ljust(2, '0'))
    return -centimes if negatif else centimes

def _lire_un_champ(brut, case):
    """Documentation retirée de la version publique."""
    texte = '' if brut is None else str(brut).strip()
    if not texte:
        return None
    nom = {'form': case['form'], 'case': case['case']}
    if case['est_nombre']:
        chiffres = texte[1:] if texte.startswith('-') else texte
        if not chiffres or not set(chiffres) <= CHIFFRES or len(chiffres) > MAX_CHIFFRES:
            raise SaisieIllisible(MESSAGE_NOMBRE.format(**nom))
        return int(texte)
    centimes = _montant_en_centimes_exacts(texte)
    if centimes is None:
        raise SaisieIllisible(MESSAGE_MONTANT.format(**nom))
    return centimes

def lire_saisie(form, cases_offertes):
    """Documentation retirée de la version publique."""
    saisie = {}
    for case in cases_offertes:
        champ = nom_du_champ(case['form'], case['case'])
        if champ in form:
            saisie.setdefault(case['form'], {})[case['case']] = _lire_un_champ(form[champ], case)
    return saisie

def fusionner_complements(en_base, saisie, cases_offertes):
    """Documentation retirée de la version publique."""
    fusion = {form: dict(par_case) for form, par_case in en_base.items()}
    for case in cases_offertes:
        form, code = case['form'], case['case']
        if code not in saisie.get(form, {}):
            continue
        valeur = saisie[form][code]
        if valeur is not None:
            fusion.setdefault(form, {})[code] = valeur
        elif code in fusion.get(form, {}):
            fusion[form][code] = None
    return fusion
