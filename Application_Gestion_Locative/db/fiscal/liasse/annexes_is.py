"""Documentation retirée de la version publique."""
import re
from dataclasses import dataclass, replace
from types import MappingProxyType

from .liasse_is import (
    COMPTES_HORS_PLAN, MODE_ARRONDI_BRUT, MODE_ARRONDI_SOMME, VARIANTE_ARRONDI_SOMME, CaseLiasse, EntreesLiasseIS,
    ErreurEntreesLiasse, RESERVE_COMPLEMENTS, VarianteChiffree, balance_de_debut, debut_depuis_ouverture,
    _complements_du_formulaire, _controler_tables, _dans_la_ligne, _degre_feuille, _dont_nul,
    _ecarts, _etat_pour, _eur, _feuilles, _marquer_incertain, _recomposer, _resoudre_triplets, _signaler, _soldes,
    appliquer_ecritures, comptes_sans_ventilation, degre_montre, totaux_du_brut, _prend,
)
from .moteur import A_SERVIR, INCERTAIN, MODE_ARRONDI_IMPOSE, SERVI, ZERO, ControleArrondi, arrondir_euro, calculer, controles_arrondis

IMMOBILISATIONS = ('2054', '2055')

CASES_IMMO_FIN_A_SAISIR = ('UN', 'US', 'UW')

CASES_IMMO_FIN_PLUS_1AN = ('UN', 'US', 'UW')
TEXTE_SAISI_IMMO = "Montant saisi par vous : la répartition à plus d'un an n'est pas déduite des comptes."

TEXTE_E3 = ("Tableaux 2054 à 2057 : les montants de début d'exercice sont lus dans le bilan d'ouverture importé "
            "(la clôture de l'exercice précédent n'est pas importée).")

COMPTES_CESSIONS = ('657', '757', '6671', '6672', '7671', '7672', '675', '775')

COMPTES_DOTATIONS = ('6811', '6871')

PORTEE_ANNEXES = {
    '2054': ('201', '203', '205', '206', '207', '208', '211', '212', '213', '214', '215', '218', '231', '232', '237', '238',
             '261', '262', '266', '267', '268', '271', '272', '273', '274', '275', '276'),
    '2055': ('2801', '2803', '2805', '2806', '2807', '2808', '2811', '2812', '2813', '2814', '2815', '2818')}
RACINE_ANNEXES = {'2054': 3, '2055': 4}
SIGNE_ANNEXES = {'2054': 1, '2055': -1}

AVIS_VENTILATION = "ventilation par poste déduite des soldes : seul le total des dotations est prouvé par le contrôle ØP = 6811"
RESERVE_REGISTRE = "déduit des soldes : registre des immobilisations requis en cas de cession, rebut ou virement (MOUVEMENTS-IMMO)"

ROLES_2054 = {'valeur brute au début': 'debut', 'augmentations par réévaluation': 'reeval',
              'acquisitions, créations, apports, virements': 'acq', 'diminutions par virement de poste à poste': 'vir',
              'diminutions par cession ou mise hors service': 'cess', 'valeur brute à la fin': 'fin',
              "valeur d'origine (réévaluation légale)": 'origine'}
REGLES_2054 = {'reeval': 'RÉÉVALUATION-NULLE', 'acq': 'MOUVEMENTS-IMMO', 'vir': 'VIREMENTS-NULS', 'cess': 'MOUVEMENTS-IMMO',
               'origine': 'RÉÉVALUATION-NULLE'}
TOTAUX_2054 = {'début': 'debut', 'fin': 'fin', 'réévaluations': 'reeval', 'acquisitions': 'acq', 'virements': 'vir',
               'cessions': 'cess', "valeur d'origine": 'origine'}
ROLES_2055 = {'amortissements au début': 'debut', "dotations de l'exercice": 'dot', 'diminutions (sorties, reprises)': 'dim',
              'amortissements à la fin': 'fin'}
REGLES_2055 = {'dot': 'MOUVEMENTS-AMORT', 'dim': 'MOUVEMENTS-AMORT'}
TOTAUX_2055 = {'début': 'debut', 'dotations': 'dot', 'diminutions': 'dim', 'fin': 'fin'}

_RE_COMPTES = re.compile(r'(RÉÉVALUATION-NULLE|VIREMENTS-NULS|DÉROGATOIRES-NULS)\(([0-9,]+)\)')
_RE_DONT = re.compile(r'DONT-NUL\(([A-Z0-9]+)\)')

def _refuser(form, motif):
    raise ErreurEntreesLiasse(f"table {form} : structure non reconnue : {motif}")

def _lire_tableau(table, form, roles, regles, totaux_roles, lignes=None, sans_compte=None):
    """Documentation retirée de la version publique."""
    postes, totaux = {}, {}
    for ligne in (table.lignes if lignes is None else lignes):
        tete, _, queue = ligne.libelle.rpartition(' : ')
        if ligne.libelle.startswith('Total '):
            role = totaux_roles.get(queue)
            if role is None:
                _refuser(form, f"total « {ligne.libelle} » : colonne inconnue")
            totaux.setdefault(tete, {})[role] = ligne.case
        elif queue in roles:
            role = roles[queue]
            colonne = 'N-1' if role == 'debut' else 'N'
            if ligne.colonne != colonne:
                _refuser(form, f"{ligne.case} : colonne {ligne.colonne} au lieu de {colonne}")
            noms = regles.get(role, ())
            noms = (noms,) if isinstance(noms, str) else noms
            if noms and not any(n in ligne.source for n in noms):
                _refuser(form, f"{ligne.case} ({queue}) : la règle {' ou '.join(noms)} n'est pas citée dans la source")
            if role in ('debut', 'fin') and ligne.mode != 'comptes' and not (sans_compte and sans_compte in ligne.source):
                _refuser(form, f"{ligne.case} : une ligne de comptes est attendue")
            postes.setdefault(tete, {})[role] = ligne.case
    if not postes:
        _refuser(form, "aucun poste")
    for nom, poste in postes.items():
        if set(poste) != set(roles.values()):
            _refuser(form, f"poste « {nom} » : colonnes {sorted(poste)} au lieu de {sorted(roles.values())}")
    par_debut = {poste['debut']: nom for nom, poste in postes.items()}
    for nom, total in totaux.items():
        if set(total) != set(totaux_roles.values()):
            _refuser(form, f"total « {nom} » : colonnes {sorted(total)} au lieu de {sorted(totaux_roles.values())}")
        ligne = table.ligne(total['debut'], 'N-1')
        if ligne.mode != 'formule' or not ligne.termes or any(code not in par_debut for _, code in ligne.termes):
            _refuser(form, f"total « {nom} » : la formule du début ne cite pas des débuts de poste")
        total['membres'] = [par_debut[code] for _, code in ligne.termes]
    return postes, totaux

def _structure(tables):
    postes54, totaux54 = _lire_tableau(tables['2054'], '2054', ROLES_2054, REGLES_2054, TOTAUX_2054)
    postes55, totaux55 = _lire_tableau(tables['2055'], '2055', ROLES_2055, REGLES_2055, TOTAUX_2055)
    regles, derogatoires, dont_nul = {}, [], {}
    for form in IMMOBILISATIONS:
        for ligne in tables[form].lignes:
            trouve = _RE_COMPTES.search(ligne.source)
            if trouve and ligne.mode == 'a_servir':
                nom, comptes = trouve.group(1), tuple(trouve.group(2).split(','))
                if nom == 'DÉROGATOIRES-NULS':
                    derogatoires.append((ligne.case, comptes))
                else:
                    regles[(form, ligne.case)] = (nom, comptes)
            dont = _RE_DONT.search(ligne.source)
            if dont and ligne.mode == 'a_servir':
                debut = dont.group(1)
                poste = [p for p in postes54.values() if p['debut'] == debut]
                if len(poste) != 1:
                    _refuser(form, f"{ligne.case} : DONT-NUL({debut}) ne cite pas un début de poste")
                dont_nul[(form, ligne.case)] = (debut, poste[0]['fin'])
    if not derogatoires:
        _refuser('2055', "aucune cellule d'amortissement dérogatoire")
    return {'2054': (postes54, totaux54), '2055': (postes55, totaux55), 'regles': regles, 'derogatoires': derogatoires,
            'dont_nul': dont_nul}

def _non_nuls(soldes, prefixes):
    """Documentation retirée de la version publique."""
    par_compte = {}
    for (compte, _), v in soldes.items():
        if compte.startswith(prefixes):
            par_compte[compte] = par_compte.get(compte, 0) + v
    return {c: v for c, v in sorted(par_compte.items()) if v != 0}

def _non_nuls_par_couple(soldes, prefixes):
    """Documentation retirée de la version publique."""
    par_compte = {}
    for (compte, _), v in soldes.items():
        if compte.startswith(prefixes) and v != 0:
            par_compte[compte] = par_compte.get(compte, 0) + v
    return dict(sorted(par_compte.items()))

def _solde_du_compte(soldes, compte):
    """Documentation retirée de la version publique."""
    return sum(v for (c, _), v in soldes.items() if c == compte)

def _poser(base, centimes, degre, reserves, avertissements):
    """Documentation retirée de la version publique."""
    euros = arrondir_euro(centimes)
    resultat = replace(base, etat=_etat_pour(euros, degre), valeur_euros=euros, valeur_centimes=centimes,
                       avertissements=tuple(avertissements),
                       arrondi={'mode': MODE_ARRONDI_BRUT, 'ecart_centimes': euros * 100 - centimes})
    return resultat, degre, tuple(reserves)

def _poser_zero(base, degre, message):
    resultat = replace(base, etat=ZERO, valeur_euros=0, valeur_centimes=0, avertissements=(message,),
                       arrondi={'mode': MODE_ARRONDI_IMPOSE, 'ecart_centimes': 0})
    return resultat, degre, ()

def _a_servir(triplet, *motifs):
    resultat, degre, reserves = triplet
    return replace(resultat, avertissements=resultat.avertissements + tuple(motifs)), degre, reserves

def _noms(comptes):
    return ', '.join(f"{c} ({_eur(v)})" for c, v in comptes.items())

def _nul_au_centime(res):
    """Documentation retirée de la version publique."""
    return res.etat == ZERO and res.valeur_centimes == 0

def cases_calculees_hors_saisie(injectees_du_formulaire, en_saisie):
    """Documentation retirée de la version publique."""
    return set(injectees_du_formulaire) - {case for case, _ in en_saisie}

def brut_s_imprime_non_nul(res):
    """Documentation retirée de la version publique."""
    return res.etat != ZERO

def _arrondi_cache_un_montant(res):
    """Documentation retirée de la version publique."""
    return res.etat == ZERO and res.valeur_centimes not in (0, None)

def _signes_anormaux_de(form, table, feuilles, avertissements):
    """Documentation retirée de la version publique."""
    for cle, (res, degre, reserves) in list(feuilles.items()):
        if table.ligne(*cle).mode == 'comptes' and res.valeur_centimes is not None and res.valeur_centimes < 0:
            motif = f"case {form} {cle[0]} : montant négatif : à reclasser"
            feuilles[cle] = (_marquer_incertain(res, motif), 'incertain', reserves)
            _signaler(avertissements, [motif])

def _non_ventiles_de(table, soldes, soldes_n1, portee):
    """Documentation retirée de la version publique."""
    lignes = [l for l in table.lignes if l.mode == 'comptes']
    trouves, variations = [], {}
    for colonne, soldes_c in (('N', soldes), ('N-1', soldes_n1)):
        if soldes_c is None:
            continue
        for compte, centimes in _non_nuls(soldes_c, portee).items():
            if not any(_dans_la_ligne(l, compte) for l in lignes if l.colonne == colonne):
                trouves.append((compte, colonne, centimes))
    if soldes_n1 is not None:
        for compte in sorted({c for c, _, _ in trouves}):
            avant, apres = _solde_du_compte(soldes_n1, compte), _solde_du_compte(soldes, compte)
            if avant != apres:
                variations[compte] = (avant, apres)
    return trouves, variations

def _motifs_variations(variations):
    """Documentation retirée de la version publique."""
    return [f"compte {compte} non ventilé : variation de {_eur(apres - avant)} entre N-1 ({_eur(avant)}) et N ({_eur(apres)}) "
            "(C-COUV)" for compte, (avant, apres) in variations.items()]

def _controler_couverture(form, table, structure_form, portee, racine, signe, soldes, soldes_n1, non_ventiles, exacts, avertissements):
    """Documentation retirée de la version publique."""
    postes, totaux = structure_form
    couverture, coherence, marques = [], {}, {}
    general = next(t for t in totaux.values() if len(t['membres']) == len(postes))
    for colonne, soldes_c in (('N', soldes), ('N-1', soldes_n1)):
        if soldes_c is None:
            continue
        role = 'fin' if colonne == 'N' else 'debut'
        de_la_classe = _non_nuls(soldes_c, portee)
        for compte, centimes in de_la_classe.items():
            if (compte, colonne, centimes) not in non_ventiles:
                continue
            quand = '' if colonne == 'N' else ' (balance N-1)'
            motif = (f"compte {compte} ({_eur(centimes)}){quand} : compte à ventiler entre les postes de la {form} : aucune "
                     "ligne ne le prend (C-COUV)")
            couverture.append((form, compte, colonne, centimes))
            _signaler(avertissements, [motif])
            prefixe = compte[:racine]
            concernes = {nom for nom, poste in postes.items()
                         if any(p.startswith(prefixe) for p in table.ligne(poste['fin'], 'N').comptes_inclus)}
            for total in totaux.values():
                if total is general or concernes & set(total['membres']):
                    marques.setdefault((form, total[role], colonne), []).append(motif)
        attendu = signe * sum(de_la_classe.values())
        exact = exacts[(general[role], colonne)]
        coherence[(form, general[role], colonne)] = {'total_centimes': exact, 'soldes_centimes': attendu}
        if exact is not None and exact != attendu:
            motif = (f"total général {general[role]} de la {form} ({_eur(exact)}) différent du total des comptes de la "
                     f"classe lus par la 2050 ({_eur(attendu)}) : écart de {_eur(abs(exact - attendu))} (cohérence 2050)")
            _signaler(avertissements, [motif])
            marques.setdefault((form, general[role], colonne), []).append(motif)
    return couverture, coherence, marques

def _appliquer_marques(cases, marques):
    """Documentation retirée de la version publique."""
    for cle, motifs in marques.items():
        case = cases[cle]
        if case.etat != A_SERVIR:
            motifs = list(dict.fromkeys(motifs))
            cases[cle] = CaseLiasse(case.form, _marquer_incertain(case.resultat, *motifs), 'incertain', case.reserves)

def _totaux_de_mouvements_de(cases, form, structure, somme):
    """Documentation retirée de la version publique."""
    postes, totaux = structure
    for total in totaux.values():
        for role, case in total.items():
            if role in ('membres', 'debut', 'fin'):
                continue
            termes = [(1, cases[(form, postes[nom][role], 'N')]) for nom in total['membres']]
            cases[(form, case, 'N')] = _recomposer(cases[(form, case, 'N')], termes, somme)

def _variantes_annexe(classe, tables, entrees):
    """Documentation retirée de la version publique."""
    somme = VARIANTE_ARRONDI_SOMME in set(entrees.variantes_actives)
    principale = classe(tables, entrees, somme)
    defaut = classe(tables, entrees, False).cases if somme else principale.cases
    seule = principale.cases if somme else classe(tables, entrees, True).cases
    variantes = MappingProxyType({VARIANTE_ARRONDI_SOMME: VarianteChiffree(
        VARIANTE_ARRONDI_SOMME, somme, MappingProxyType(dict(seule)), MappingProxyType(_ecarts(defaut, seule)))})
    return principale, variantes, somme

class _Evaluation:
    """Documentation retirée de la version publique."""

    def __init__(self, tables, entrees, somme_des_cases):
        self.avertissements = []
        self.somme = somme_des_cases
        self.tables = tables
        structure = _structure(tables)
        self.structure = structure
        balance = appliquer_ecritures(entrees.balance_n, entrees.ecritures_variante)
        hors_plan = dict(COMPTES_HORS_PLAN)
        for prefixe in entrees.comptes_supprimes:
            hors_plan.setdefault(prefixe, None)
        self.soldes = _soldes(balance)
        debut = balance_de_debut(entrees)
        self.soldes_n1 = None if debut is None else _soldes(debut)
        if debut_depuis_ouverture(entrees):
            _signaler(self.avertissements, [TEXTE_E3])
        ambigus = comptes_sans_ventilation(entrees.balance_n, entrees.ecritures_variante)
        feuilles, dont_nul_saisis = {}, {}
        for form in IMMOBILISATIONS:
            table = tables[form]
            moteur_c, dont_nul_c = _complements_du_formulaire(form, table, entrees.complements.get(form, {}),
                                                              structure['dont_nul'])
            brut = calculer(table, balance, debut, (), moteur_c)
            feuilles[form] = _feuilles(form, table, brut, {}, hors_plan, self.soldes, entrees, self.avertissements, ambigus)
            dont_nul_saisis[form] = (brut, dont_nul_c)
        self.feuilles = feuilles
        self._signes_anormaux()
        self._detecter_couverture()
        poses = {form: {} for form in IMMOBILISATIONS}
        self._amortissements(structure, poses['2055'])
        self._immobilisations(structure, poses['2054'])
        self._parts_nulles(structure, poses, dont_nul_saisis)
        self.exacts, self.triplets = {}, {}
        for form in IMMOBILISATIONS:
            fusion = {**feuilles[form], **poses[form]}
            self.exacts[form] = totaux_du_brut(tables[form], {k: v[0] for k, v in fusion.items()})
            self.triplets[form] = _resoudre_triplets(tables[form], fusion, self.exacts[form], somme_des_cases)
        self.cases = {(form, *cle): CaseLiasse(form, *t) for form in IMMOBILISATIONS for cle, t in self.triplets[form].items()}
        for form in IMMOBILISATIONS:
            self._totaux_de_mouvements(form, structure[form])
        self._couverture_et_coherence()

    def _signes_anormaux(self):
        """Documentation retirée de la version publique."""
        for form in IMMOBILISATIONS:
            _signes_anormaux_de(form, self.tables[form], self.feuilles[form], self.avertissements)

    def _signes_de(self, *triplets):
        return tuple(a for t in triplets for a in t[0].avertissements if 'montant négatif' in a)

    def _detecter_couverture(self):
        """Documentation retirée de la version publique."""
        self.non_ventiles, self.variations = {}, {}
        for form in IMMOBILISATIONS:
            self.non_ventiles[form], self.variations[form] = _non_ventiles_de(self.tables[form], self.soldes, self.soldes_n1,
                                                                              PORTEE_ANNEXES[form])

    def _motifs_non_ventiles(self, form):
        return _motifs_variations(self.variations[form])

    def _couverture_et_coherence(self):
        """Documentation retirée de la version publique."""
        self.controle_couverture, self.controle_coherence = [], {}
        marques = {}
        for form in IMMOBILISATIONS:
            couverture, coherence, marques_form = _controler_couverture(
                form, self.tables[form], self.structure[form], PORTEE_ANNEXES[form], RACINE_ANNEXES[form], SIGNE_ANNEXES[form],
                self.soldes, self.soldes_n1, self.non_ventiles[form], self.exacts[form], self.avertissements)
            self.controle_couverture.extend(couverture)
            self.controle_coherence.update(coherence)
            marques.update(marques_form)
        _appliquer_marques(self.cases, marques)

    def _amortissements(self, structure, poses):
        postes, _ = structure['2055']
        f = self.feuilles['2055']
        n1 = self.soldes_n1 is not None
        cessions = _non_nuls(self.soldes, COMPTES_CESSIONS)
        non_ventiles = self._motifs_non_ventiles('2055')
        lignes, exact_total, verifiable = [], 0, True
        for nom, poste in postes.items():
            debut, fin = f[(poste['debut'], 'N-1')], f[(poste['fin'], 'N')]
            dc, fc = debut[0].valeur_centimes, fin[0].valeur_centimes
            raison = None
            if not n1 or dc is None or fc is None:
                raison = "balance N-1 absente"
            elif cessions:
                raison = f"compte {_noms(cessions)} : cession ou sortie possible"
            elif fc < dc:
                raison = "amortissements en baisse : sortie ou reprise possible"
            if non_ventiles:
                raison = ' ; '.join(([raison] if raison else []) + non_ventiles)
            if raison:
                verifiable = False
            else:
                exact_total += fc - dc
            lignes.append((nom, poste, debut, fin, dc, fc, raison))
        dotations = _non_nuls(self.soldes, COMPTES_DOTATIONS)
        c6811 = sum(dotations.values())
        ecart = exact_total - c6811 if verifiable else None
        self.controle_op = MappingProxyType({'op_centimes': exact_total if verifiable else None, 'dotations_6811_centimes': c6811,
                                             'ecart_centimes': ecart, 'verifiable': verifiable,
                                             'non_ventiles': tuple(non_ventiles)})
        if verifiable and ecart == 0:
            base, avis_controle = 'certain', ()
        elif verifiable:
            avis_controle = (f"dotations de la 2055 ({_eur(exact_total)}) différentes des dotations aux amortissements du compte de "
                             f"résultat ({_eur(c6811)}) : écart de {_eur(abs(ecart))} (contrôle ØP = 6811)",)
            base = 'incertain'
            _signaler(self.avertissements, avis_controle)
        else:
            base = 'probable'
            avis_controle = ("contrôle ØP = 6811 non vérifiable : une ligne des amortissements est à renseigner",)
        self.raisons_amortissements = [(nom, raison) for nom, _, _, _, _, _, raison in lignes if raison]
        for nom, poste, debut, fin, dc, fc, raison in lignes:
            dot, dim = f[(poste['dot'], 'N')], f[(poste['dim'], 'N')]
            if raison:
                motif = f"mouvement non déduit ({nom}) : {raison} (MOUVEMENTS-AMORT)"
                _signaler(self.avertissements, [motif])
                poses[(poste['dot'], 'N')], poses[(poste['dim'], 'N')] = _a_servir(dot, motif), _a_servir(dim, motif)
                continue
            degre, reserves = degre_montre([(base, ()), (debut[1], debut[2]), (fin[1], fin[2])])
            signes = self._signes_de(debut, fin)

            ventilation = (AVIS_VENTILATION,) if base == 'certain' else ()
            poses[(poste['dot'], 'N')] = _poser(dot[0], fc - dc, degre, reserves, avis_controle + ventilation + signes)
            poses[(poste['dim'], 'N')] = _poser(dim[0], 0, degre, reserves, avis_controle + signes)

    def _immobilisations(self, structure, poses):
        postes, _ = structure['2054']
        f = self.feuilles['2054']
        n1 = self.soldes_n1 is not None
        cessions = _non_nuls(self.soldes, COMPTES_CESSIONS)
        baisses = [nom for nom, p in postes.items()
                   if None not in (f[(p['debut'], 'N-1')][0].valeur_centimes, f[(p['fin'], 'N')][0].valeur_centimes)
                   and f[(p['fin'], 'N')][0].valeur_centimes < f[(p['debut'], 'N-1')][0].valeur_centimes]
        controle = self.controle_op
        raisons = []
        if not n1:
            raisons.append("balance N-1 absente")
        if cessions:
            raisons.append(f"compte {_noms(cessions)} : cession ou sortie possible")
        if baisses:
            raisons.append(f"ligne en baisse ({', '.join(baisses)}) : cession ou mise au rebut possible")
        raisons.extend(self._motifs_non_ventiles('2054'))
        if not controle['verifiable']:
            raisons.append("contrôle ØP = 6811 non vérifiable")
        elif controle['ecart_centimes'] != 0:
            raisons.append(f"dotations de la 2055 différentes de 6811 (écart de {_eur(abs(controle['ecart_centimes']))})")
        self.raisons_immobilisations = raisons
        motif = None
        if raisons:
            motif = f"mouvements non déduits : {' ; '.join(raisons)} (MOUVEMENTS-IMMO)"
            _signaler(self.avertissements, [motif])
        for nom, poste in postes.items():
            debut, fin = f[(poste['debut'], 'N-1')], f[(poste['fin'], 'N')]
            en_cours = self._virements_possibles(structure, poste, debut, fin) if not motif else None
            if en_cours:
                _signaler(self.avertissements, [en_cours])
            for role in ('acq', 'cess'):
                triplet = f[(poste[role], 'N')]
                if motif:
                    poses[(poste[role], 'N')] = _a_servir(triplet, motif)
                elif role == 'acq' and en_cours:
                    poses[(poste[role], 'N')] = _a_servir(triplet, en_cours)
                else:
                    centimes = fin[0].valeur_centimes - debut[0].valeur_centimes if role == 'acq' else 0
                    degre, reserves = degre_montre([('probable', ()), (debut[1], debut[2]), (fin[1], fin[2])])
                    poses[(poste[role], 'N')] = _poser(triplet[0], centimes, degre, reserves,
                                                       (RESERVE_REGISTRE,) + self._signes_de(debut, fin))
            for role in ('reeval', 'vir', 'origine'):
                case = poste[role]
                nom_regle, comptes = structure['regles'][('2054', case)]
                poses[(case, 'N')] = self._regle_nulle('2054', case, nom_regle, comptes, f[(case, 'N')], n1)

    def _virements_possibles(self, structure, poste, debut, fin):
        """Documentation retirée de la version publique."""
        _, comptes = structure['regles'][('2054', poste['vir'])]
        propres = tuple(c for c in self.tables['2054'].ligne(poste['debut'], 'N-1').comptes_inclus if c.startswith(comptes))
        if not propres:
            return None
        presents = _non_nuls(self.soldes, propres)
        presents.update({c: v for c, v in _non_nuls(self.soldes_n1, propres).items() if c not in presents})
        if not presents:
            return None
        return (f"compte {', '.join(presents)} : solde non nul en N ou en N-1, un virement d'en-cours n'est pas exclu : "
                "acquisitions non déduites (VIREMENTS-NULS)")

    def _regle_nulle(self, form, case, nom_regle, comptes, triplet, n1):
        """Documentation retirée de la version publique."""
        presents = _non_nuls(self.soldes, comptes)
        if self.soldes_n1 is not None:
            presents.update({c: v for c, v in _non_nuls(self.soldes_n1, comptes).items() if c not in presents})
        ligne = self.tables[form].ligne(case, 'N')
        if presents:
            return _a_servir(triplet, f"compte {', '.join(presents)} : solde non nul, la case est à renseigner ({nom_regle})")
        if nom_regle == 'VIREMENTS-NULS' and not n1:
            return _a_servir(triplet, f"balance N-1 absente : virements non vérifiables ({nom_regle})")
        return _poser_zero(triplet[0], ligne.degre, f"aucun solde sur les comptes {', '.join(comptes)} : case nulle ({nom_regle})")

    def _parts_nulles(self, structure, poses, dont_nul_saisis):
        f55 = self.feuilles['2055']
        for case, comptes in structure['derogatoires']:
            triplet = f55[(case, 'N')]
            presents = _non_nuls(self.soldes, comptes)
            if self.soldes_n1 is not None:
                presents.update({c: v for c, v in _non_nuls(self.soldes_n1, comptes).items() if c not in presents})
            ligne = self.tables['2055'].ligne(case, 'N')
            if presents:
                motif = f"compte {', '.join(presents)} : amortissements dérogatoires, cellule à renseigner (DÉROGATOIRES-NULS)"
                _signaler(self.avertissements, [motif])
                poses['2055'][(case, 'N')] = _a_servir(triplet, motif)
            else:
                poses['2055'][(case, 'N')] = _poser_zero(
                    triplet[0], ligne.degre, f"aucun solde sur les comptes {', '.join(comptes)} (DÉROGATOIRES-NULS)")
        f54 = self.feuilles['2054']
        brut, saisis = dont_nul_saisis['2054']
        for (form, case), (debut, fin) in structure['dont_nul'].items():
            ligne = self.tables['2054'].ligne(case, 'N')
            meres = [f54[(debut, 'N-1')], f54[(fin, 'N')]]
            res, saisi = _dont_nul('2054', ligne, f54[(case, 'N')][0], brut, saisis, meres=(debut, fin),
                                   etats_meres=[SERVI if _arrondi_cache_un_montant(m[0]) else m[0].etat for m in meres])
            impose = False
            if saisi:
                centimes = res.valeur_centimes
                valeurs = [m[0].valeur_centimes for m in meres]
                if centimes < 0 or (None not in valeurs and centimes > max(valeurs)):
                    motif = (f"case 2054 {case} : part « dont composants » négative ou supérieure à sa ligne ({debut}, {fin}) : "
                             "à reclasser")
                    res, impose = replace(res, etat=INCERTAIN, avertissements=res.avertissements + (motif,)), True
                    _signaler(self.avertissements, [motif])
            degre, reserves = _degre_feuille('2054', ligne, res, saisi, impose)
            poses['2054'][(case, 'N')] = (res, degre, reserves)

    def _totaux_de_mouvements(self, form, structure):
        _totaux_de_mouvements_de(self.cases, form, structure, self.somme)

@dataclass(frozen=True)
class ResultatImmobilisations:
    """Documentation retirée de la version publique."""
    cases: object
    controles: object
    variantes: object
    avertissements: tuple
    mode_arrondi: str

SENS_HORIZONTAL = {'2054': (('reeval', 1), ('acq', 1), ('vir', -1), ('cess', -1)), '2055': (('dot', 1), ('dim', -1))}

def _controles_horizontaux(structure, cases):
    """Documentation retirée de la version publique."""
    sortie = {}
    for form in IMMOBILISATIONS:
        postes, _ = structure[form]
        for nom, poste in postes.items():
            roles = [('debut', 1)] + list(SENS_HORIZONTAL[form])
            cellules = [cases[(form, poste[r], 'N-1' if r == 'debut' else 'N')] for r, _ in roles]
            fin = cases[(form, poste['fin'], 'N')]
            if fin.valeur_euros is None or any(c.valeur_euros is None for c in cellules):
                continue
            somme = sum(s * c.valeur_euros for (_, s), c in zip(roles, cellules))
            if somme != fin.valeur_euros:
                sortie[(form, f"H-{poste['fin']}", 'N')] = ControleArrondi(
                    f"horizontal : {nom}", 'N', tuple(poste[r] for r, _ in roles) + (poste['fin'],), somme, fin.valeur_euros,
                    somme - fin.valeur_euros, ())
    return sortie

def _controles_arrondis(tables, cases):
    """Documentation retirée de la version publique."""
    sortie = {}
    for form in IMMOBILISATIONS:
        resultats = {(k[1], k[2]): c.resultat for k, c in cases.items() if k[0] == form}
        for ligne in tables[form].lignes:
            if ligne.mode == 'formule' and len(ligne.termes) > 1 and all(s == 1 for s, _ in ligne.termes):
                groupe = controles_arrondis(resultats, {ligne.case: [code for _, code in ligne.termes]}, colonne=ligne.colonne)
                sortie[(form, ligne.case, ligne.colonne)] = groupe[ligne.case]
    return MappingProxyType(sortie)

def calculer_immobilisations(tables, entrees):
    """Documentation retirée de la version publique."""
    _controler_tables(tables, IMMOBILISATIONS)
    if not isinstance(entrees, EntreesLiasseIS):
        raise ErreurEntreesLiasse(f"entrees : un EntreesLiasseIS est attendu, reçu {type(entrees).__name__}")
    principale, variantes, somme = _variantes_annexe(_Evaluation, tables, entrees)
    controles = MappingProxyType({
        'ØP-6811': principale.controle_op,
        'mouvements-2054': tuple(principale.raisons_immobilisations),
        'mouvements-2055': tuple(principale.raisons_amortissements),
        'arrondis': MappingProxyType({**_controles_arrondis(tables, principale.cases),
                                      **_controles_horizontaux(principale.structure, principale.cases)}),
        'couverture': tuple(principale.controle_couverture),
        'coherence-2050': MappingProxyType(dict(principale.controle_coherence))})
    return ResultatImmobilisations(cases=MappingProxyType(dict(principale.cases)), controles=controles, variantes=variantes,
                                   avertissements=tuple(principale.avertissements),
                                   mode_arrondi=MODE_ARRONDI_SOMME if somme else MODE_ARRONDI_BRUT)

PROVISIONS = ('2056',)
ECHEANCES = ('2057',)

FAMILLES_PROVISIONS = {'REG': (('6872', '6873', '6874'), ('7872', '7873', '7874')),
                       'RC': (('6815', '6865', '6875'), ('7815', '7865', '7875')),
                       'DEP': (('6816', '6817', '6866', '6876'), ('7816', '7817', '7866', '7876'))}

CONTROLES_PROVISIONS = {'dot': ('UE', 'UG', 'UJ'), 'dim': ('UF', 'UH', 'UK')}

PORTEE_PROVISIONS = ('14', '151', '152', '153', '154', '155', '156', '157', '158', '2901', '2903', '2905', '2906', '2907', '2908', '2911',
                     '2912', '2913', '2914', '2915', '2918', '2931', '2932', '2961', '2962', '2966', '2967', '2968', '2971', '2972',
                     '2973', '2974', '2975', '2976', '391', '392', '393', '394', '395', '397', '491', '495', '496', '59')
RACINE_PROVISIONS = 2
SIGNE_PROVISIONS = -1

CASE_AUTRES_REGLEMENTEES = '3Y'

AVIS_PROVISIONS = "mouvement déduit des soldes de début et de fin : ventilation par poste non prouvée (MOUVEMENTS-PROVISIONS)"
AVIS_EMPRUNTS = ("mouvement déduit des soldes : tableau d'amortissement requis en cas de nouvel emprunt ou de remboursement "
                 "anticipé (MOUVEMENTS-EMPRUNTS)")

ROLES_2056 = {'montant au début': 'debut', 'début': 'debut', 'augmentations (dotations)': 'dot', 'augmentations': 'dot',
              'diminutions (reprises)': 'dim', 'diminutions': 'dim', 'montant à la fin': 'fin', 'fin': 'fin'}
REGLES_2056 = {'dot': ('MOUVEMENTS-PROVISIONS', 'PROVISION-SANS-COMPTE'), 'dim': ('MOUVEMENTS-PROVISIONS', 'PROVISION-SANS-COMPTE')}
TOTAUX_2056 = {'début': 'debut', 'augmentations': 'dot', 'diminutions': 'dim', 'fin': 'fin'}

_RE_FAMILLE = re.compile(r'MOUVEMENTS-PROVISIONS\(([A-Z]+)\)')
_RE_SANS_COMPTE = re.compile(r'PROVISION-SANS-COMPTE \(zéro si aucun compte ([0-9,]+) ;')
_RE_DONT_PROVISIONS = re.compile(r'DONT-NUL\(([^)]+)\)')

TOTAL_CREANCES, TOTAL_DETTES = 'VT', 'VY'
ECHEANCE_CREANCES_1AN, ECHEANCE_CREANCES_PLUS, ECHEANCE_DETTES_1AN = 'VU', 'VV', 'VZ'
DETTES_A_UN_AN = ('VG', '8B', '8C', '8D', '8E', 'VW', 'VQ', '8L', 'VI')
DETTES_NULLES = ('7Y', '7Z', 'VX', '8J', '8K', 'Z2')
ECHEANCES_DETTES = {'1AN': 'à un an au plus', '1A5': 'à plus d\'un an et cinq ans au plus', '5ANS': 'à plus de cinq ans'}
_RE_ECHEANCE = re.compile(r'^(.+)-(1AN|1A5|5ANS)$')
_RE_IMMO_FIN = re.compile(r'ÉCHÉANCES-IMMO-FIN\(([A-Z0-9]+)\)')
_RE_MOUVEMENT_COMPTE = re.compile(r'MOUVEMENTS-(PRÊTS|EMPRUNTS)\(([0-9]+)\)')
_RE_COMPLEMENT_CREANCES = re.compile(r'complément (R-[A-Z0-9-]+)\)')

CASES_2050_CREANCES = ('BB', 'BF', 'BH', 'BX', 'BZ', 'CH')
CASES_2051_DETTES = ('DS', 'DT', 'DU', 'R-455C', 'R-ASSOC-C', 'R-DVAUT', 'D1', 'DW', 'DX', 'DY', 'DZ', 'EA', 'EB')
LECTURES_2057 = {
    TOTAL_CREANCES: (
        (('267', '268'), (), 'debit-credit'), (('274',), (), 'debit-credit'), (('275', '276'), (), 'debit-credit'),
        (('411', '413', '416', '418'), (), 'solde-debiteur'),
        (('40', '4191', '4196', '4197', '4198', '42', '43', '44', '45', '46'), ('4091', '4562'), 'solde-debiteur'),
        (('486',), (), 'debit-credit')),
    TOTAL_DETTES: (
        (('161',), (), 'solde-crediteur'), (('163',), (), 'solde-crediteur'),
        (('164', '1688', '512', '514', '5181', '5186', '519'), (), 'solde-crediteur'), (('455',), (), 'solde-crediteur'),
        (('451', '456', '458'), (), 'solde-crediteur'),
        (('165', '166', '1675', '1681', '1682', '1685', '1687', '17', '426'), (), 'solde-crediteur'),
        (('52',), (), 'solde-crediteur'), (('4191',), (), 'solde-crediteur'),
        (('401', '403', '4081', '4088'), (), 'solde-crediteur'), (('42', '43', '44'), ('426',), 'solde-crediteur'),
        (('404', '405', '4084', '269', '279'), (), 'solde-crediteur'),
        (('409', '411', '413', '416', '418', '4196', '4197', '4198', '457', '462', '464', '465', '467', '468', '509'), (),
         'solde-crediteur'),
        (('487',), (), 'credit-debit'))}

LIGNES_EMPRUNTS = ('7Y', '7Z', 'VG', 'VH', '8A')
CLASSES_EMPRUNTS = ('16', '17')
EXCLUS_EMPRUNTS = ('165', '1618', '1638', '1648', '1668', '1688', '1718', '1748', '1788')
AVIS_AUCUN_EMPRUNT_NOUVEAU = "aucun emprunt nouveau supposé ; le tableau d'amortissement prime (4e)"
PORTEE_ECHEANCES = tuple(sorted({p for lectures in LECTURES_2057.values() for inclus, _, _ in lectures for p in inclus}))
PORTEE_CREANCES = tuple(sorted({p for inclus, _, _ in LECTURES_2057[TOTAL_CREANCES] for p in inclus}))
PORTEE_DETTES = tuple(sorted({p for inclus, _, _ in LECTURES_2057[TOTAL_DETTES] for p in inclus}))

def _lu_par_sens(soldes, inclus, exclus, sens):
    """Documentation retirée de la version publique."""
    total = 0
    for (compte, _), v in soldes.items():
        if not compte.startswith(inclus) or (exclus and compte.startswith(exclus)):
            continue
        if sens == 'debit-credit':
            total += v
        elif sens == 'credit-debit':
            total -= v
        elif sens == 'solde-debiteur':
            total += max(v, 0)
        else:
            total += max(-v, 0)
    return total

def _structure_provisions(table):
    """Documentation retirée de la version publique."""
    lignes = [l for l in table.lignes if not l.libelle.startswith('dont ')]
    postes, totaux = _lire_tableau(table, '2056', ROLES_2056, REGLES_2056, TOTAUX_2056, lignes, 'PROVISION-SANS-COMPTE')
    familles, sans_compte = {}, {}
    for nom, poste in postes.items():
        sources = [table.ligne(poste[r], 'N').source for r in ('dot', 'dim')]
        trouves = [(_RE_FAMILLE.search(s), _RE_SANS_COMPTE.search(s)) for s in sources]
        if any(bool(f) == bool(c) for f, c in trouves):
            _refuser('2056', f"poste « {nom} » : une famille de mouvements ou une règle sans compte, et une seule, est attendue")
        if trouves[0][0]:
            if len({t[0].group(1) for t in trouves}) != 1 or trouves[0][0].group(1) not in FAMILLES_PROVISIONS:
                _refuser('2056', f"poste « {nom} » : famille de mouvements inconnue ou différente entre dotations et reprises")
            familles[nom] = trouves[0][0].group(1)
        else:
            sans_compte[nom] = tuple(trouves[0][1].group(1).split(','))
    dont_nul = {}
    for ligne in table.lignes:
        trouve = _RE_DONT_PROVISIONS.search(ligne.source)
        if trouve and ligne.mode == 'a_servir':
            mere = trouve.group(1)
            if (mere, ligne.colonne) not in table:
                _refuser('2056', f"{ligne.case} : DONT-NUL({mere}) ne cite pas une case de la même colonne")
            dont_nul[('2056', ligne.case)] = (mere, ligne.colonne)
    if not dont_nul or not sans_compte or not familles:
        _refuser('2056', "aucune part « dont », aucun poste sans compte ou aucune famille de mouvements")
    if (CASE_AUTRES_REGLEMENTEES, 'N-1') not in table:
        _refuser('2056', f"la ligne {CASE_AUTRES_REGLEMENTEES} (autres provisions réglementées) est attendue")
    complements = {('2056', poste[r]) for nom, poste in postes.items() if nom in sans_compte for r in poste}
    return {'2056': (postes, totaux), 'familles': familles, 'sans_compte': sans_compte, 'dont_nul': dont_nul,
            'complements': complements, 'comptes_des_prets': table.ligne(CASE_AUTRES_REGLEMENTEES, 'N-1').comptes_inclus}

def _structure_echeances(table):
    """Documentation retirée de la version publique."""
    cellules, split = {}, {}
    for ligne in table.lignes:
        trouve = _RE_ECHEANCE.match(ligne.case)
        if trouve and 'ÉCHÉANCES-DETTES' in ligne.source:
            cellules.setdefault(trouve.group(1), {})[trouve.group(2)] = ligne.case
    for code, par_echeance in cellules.items():
        if set(par_echeance) != set(ECHEANCES_DETTES) or (code, 'N') not in table or table.ligne(code, 'N').mode == 'formule':
            _refuser('2057', f"{code} : trois échéances et une ligne de brut sont attendues")
        plus = [f'R-{code}-PLUS-1AN', f'R-{code}-PLUS-5ANS']
        if all((c, 'N') in table for c in plus):
            split[code] = tuple(plus)
    classes = [set(DETTES_A_UN_AN), set(DETTES_NULLES), set(split)]
    if set(cellules) != set().union(*classes) or sum(map(len, classes)) != len(cellules):
        _refuser('2057', "le classement des dettes (un an, nulles, réparties par complément) ne couvre pas les cellules exactement une fois")
    immo = {}
    for ligne in table.lignes:
        trouve = _RE_IMMO_FIN.search(ligne.source)
        if trouve:
            immo.setdefault(trouve.group(1), []).append(ligne.case)
    mouvements = {}
    for ligne in table.lignes:
        trouve = _RE_MOUVEMENT_COMPTE.search(ligne.source)
        if trouve:
            mouvements.setdefault((trouve.group(1), trouve.group(2)), []).append(ligne.case)
    if set(mouvements) != {('PRÊTS', '274'), ('EMPRUNTS', '164')} or any(len(v) != 2 for v in mouvements.values()):
        _refuser('2057', "mouvements des prêts (274) et des emprunts (164) : deux cellules chacun sont attendues")
    sources = {c: table.ligne(c, 'N').source for c in (TOTAL_CREANCES, TOTAL_DETTES, ECHEANCE_CREANCES_1AN, ECHEANCE_CREANCES_PLUS,
                                                       ECHEANCE_DETTES_1AN)}
    complement = _RE_COMPLEMENT_CREANCES.search(sources[ECHEANCE_CREANCES_PLUS])
    if (not complement or (complement.group(1), 'N') not in table or 'ÉCHÉANCES-CRÉANCES' not in sources[ECHEANCE_CREANCES_1AN]
            or 'ÉCHÉANCES-DETTES' not in sources[ECHEANCE_DETTES_1AN]):
        _refuser('2057', "VU, VV ou VZ ne citent pas leur règle d'échéances")
    return {'dettes': cellules, 'split': split, 'immo': immo, 'mouvements': mouvements, 'complement_creances': complement.group(1)}

@dataclass(frozen=True)
class ResultatAnnexe:
    """Documentation retirée de la version publique."""
    cases: object
    controles: object
    variantes: object
    avertissements: tuple
    mode_arrondi: str

def _base_evaluation(self, form, tables, entrees, somme_des_cases):
    """Documentation retirée de la version publique."""
    self.avertissements, self.somme, self.table, self.entrees = [], somme_des_cases, tables[form], entrees
    balance = appliquer_ecritures(entrees.balance_n, entrees.ecritures_variante)
    self.hors_plan = dict(COMPTES_HORS_PLAN)
    for prefixe in entrees.comptes_supprimes:
        self.hors_plan.setdefault(prefixe, None)
    self.soldes = _soldes(balance)
    self.debut = balance_de_debut(entrees)
    self.soldes_n1 = None if self.debut is None else _soldes(self.debut)
    self.n1 = self.soldes_n1 is not None
    self.balance, self.ambigus = balance, comptes_sans_ventilation(entrees.balance_n, entrees.ecritures_variante)

def _signes_de(*triplets):
    return tuple(a for t in triplets for a in t[0].avertissements if 'montant négatif' in a)

class _EvaluationProvisions:
    """Documentation retirée de la version publique."""

    def __init__(self, tables, entrees, somme_des_cases):
        _base_evaluation(self, '2056', tables, entrees, somme_des_cases)
        table = self.table
        structure = self.structure = _structure_provisions(table)
        par_moteur, self.saisis = _complements_du_formulaire('2056', table, entrees.complements.get('2056', {}),
                                                             {**structure['dont_nul'], **{c: None for c in structure['complements']}})
        brut = calculer(table, self.balance, self.debut, (), par_moteur)
        self.feuilles = _feuilles('2056', table, brut, {}, self.hors_plan, self.soldes, entrees, self.avertissements, self.ambigus)
        _signes_anormaux_de('2056', table, self.feuilles, self.avertissements)
        self.non_ventiles, self.variations = _non_ventiles_de(table, self.soldes, self.soldes_n1, PORTEE_PROVISIONS)
        poses = {}
        self.raisons = []
        self._mouvements(structure, poses)
        self.controle_mouvements, self.prouve = {}, {}
        self._controler_mouvements(structure, poses)
        self._parts(structure, poses)
        fusion = {**self.feuilles, **poses}
        self.exacts = totaux_du_brut(table, {k: v[0] for k, v in fusion.items()})
        triplets = _resoudre_triplets(table, fusion, self.exacts, somme_des_cases)
        self.cases = {('2056', *cle): CaseLiasse('2056', *t) for cle, t in triplets.items()}
        _totaux_de_mouvements_de(self.cases, '2056', structure['2056'], somme_des_cases)
        self._degre_des_totaux_prouves(structure)
        self.controle_couverture, self.controle_coherence, marques = _controler_couverture(
            '2056', table, structure['2056'], PORTEE_PROVISIONS, RACINE_PROVISIONS, SIGNE_PROVISIONS, self.soldes, self.soldes_n1,
            self.non_ventiles, self.exacts, self.avertissements)
        _appliquer_marques(self.cases, marques)

    def _mouvements(self, structure, poses):
        postes, _ = structure['2056']
        f = self.feuilles
        variations = _motifs_variations(self.variations)
        for nom, poste in postes.items():
            if nom in structure['sans_compte']:
                self._sans_compte(nom, poste, structure['sans_compte'][nom], poses)
                continue
            debit, credit = FAMILLES_PROVISIONS[structure['familles'][nom]]
            debut, fin = f[(poste['debut'], 'N-1')], f[(poste['fin'], 'N')]
            dc, fc = debut[0].valeur_centimes, fin[0].valeur_centimes
            raisons = []
            if not self.n1 or dc is None or fc is None:
                raisons.append("balance N-1 absente")
            dotations, reprises = _non_nuls(self.soldes, debit), _non_nuls(self.soldes, credit)
            if not raisons:

                ecart = fc - dc
                if ecart > 0 and reprises:
                    raisons.append(f"variation du poste positive mais reprises de la famille non nulles ({_noms(reprises)}) : "
                                   "mouvements non séparables")
                elif ecart < 0 and dotations:
                    raisons.append(f"variation du poste négative mais dotations de la famille non nulles ({_noms(dotations)}) : "
                                   "mouvements non séparables")
                elif ecart == 0 and reprises and dotations:
                    raisons.append(f"variation du poste nulle mais dotations et reprises de la famille non nulles (dotations : "
                                   f"{_noms(dotations)} ; reprises : {_noms(reprises)}) : mouvements non séparables")
            raisons.extend(variations)
            dot, dim = f[(poste['dot'], 'N')], f[(poste['dim'], 'N')]
            if raisons:
                motif = f"mouvement non déduit ({nom}) : {' ; '.join(raisons)} (MOUVEMENTS-PROVISIONS)"
                _signaler(self.avertissements, [motif])
                self.raisons.append((nom, ' ; '.join(raisons)))
                poses[(poste['dot'], 'N')], poses[(poste['dim'], 'N')] = _a_servir(dot, motif), _a_servir(dim, motif)
                continue
            degre, reserves = degre_montre([(self.table.ligne(poste['dot'], 'N').degre, ()), (debut[1], debut[2]), (fin[1], fin[2])])
            signes = _signes_de(debut, fin)
            poses[(poste['dot'], 'N')] = _poser(dot[0], max(fc - dc, 0), degre, reserves, (AVIS_PROVISIONS,) + signes)
            poses[(poste['dim'], 'N')] = _poser(dim[0], max(dc - fc, 0), degre, reserves, (AVIS_PROVISIONS,) + signes)

    def _comptes_de_pret(self, soldes, comptes):
        """Documentation retirée de la version publique."""
        propres = self.structure['comptes_des_prets']
        lignes = [l for l in self.table.lignes if l.mode == 'comptes']
        return {c: v for c, v in _non_nuls(soldes, comptes).items()
                if c.startswith(propres) or not any(_dans_la_ligne(l, c) for l in lignes)}

    def _sans_compte(self, nom, poste, comptes, poses):
        """Documentation retirée de la version publique."""
        for role, colonne in (('debut', 'N-1'), ('dot', 'N'), ('dim', 'N'), ('fin', 'N')):
            cle = (poste[role], colonne)
            triplet, ligne = self.feuilles[cle], self.table.ligne(*cle)
            sources = {'debut': [self.soldes_n1], 'fin': [self.soldes]}.get(role, [self.soldes, self.soldes_n1])
            presents = {}
            for soldes in sources:
                if soldes is not None:
                    presents.update({c: v for c, v in self._comptes_de_pret(soldes, comptes).items() if c not in presents})
            if None in sources:
                poses[cle] = _a_servir(triplet, f"balance N-1 absente : cellule non vérifiable (PROVISION-SANS-COMPTE, {nom})")
            elif not presents:
                poses[cle] = _poser_zero(triplet[0], ligne.degre,
                                         f"aucun solde sur les comptes {', '.join(comptes)} : case nulle (PROVISION-SANS-COMPTE)")
            elif self.saisis.get(poste[role]) is None:
                motif = (f"compte {', '.join(presents)} : solde non nul, cellule à renseigner ({nom}, PROVISION-SANS-COMPTE)")
                _signaler(self.avertissements, [motif])
                poses[cle] = _a_servir(triplet, motif)
            else:
                poses[cle] = _poser(triplet[0], self.saisis[poste[role]], ligne.degre, (RESERVE_COMPLEMENTS,), ())

    def _controler_mouvements(self, structure, poses):
        """Documentation retirée de la version publique."""
        postes, _ = structure['2056']
        for role, codes in CONTROLES_PROVISIONS.items():
            cellules = {nom: poses[(p[role], 'N')] for nom, p in postes.items()}
            valeurs = [t[0].valeur_centimes for t in cellules.values()]
            comptes = sum(self.feuilles[(c, 'N')][0].valeur_centimes for c in codes)
            verifiable = None not in valeurs
            somme = sum(valeurs) if verifiable else None
            ecart = somme - comptes if verifiable else None
            self.controle_mouvements[role] = {'mouvements_centimes': somme, 'comptes_centimes': comptes, 'ecart_centimes': ecart,
                                              'verifiable': verifiable}
            self.prouve[role] = verifiable and ecart == 0
            if verifiable and ecart != 0:
                nom_total = 'UB' if role == 'dot' else 'UC'
                motif = (f"{'dotations' if role == 'dot' else 'reprises'} de la 2056 ({_eur(somme)}) différentes des comptes de "
                         f"résultat {'+'.join(codes)} ({_eur(comptes)}) : écart de {_eur(abs(ecart))} (contrôle {nom_total})")
                _signaler(self.avertissements, [motif])
                for nom, p in postes.items():
                    cle = (p[role], 'N')
                    if poses[cle][0].etat != A_SERVIR:
                        res, degre, reserves = poses[cle]
                        poses[cle] = (_marquer_incertain(res, motif), 'incertain', reserves)

    def _parts(self, structure, poses):
        """Documentation retirée de la version publique."""
        for (form, case), (mere, colonne) in structure['dont_nul'].items():
            ligne = self.table.ligne(case, colonne)
            triplet = poses.get((mere, colonne)) or self.feuilles[(mere, colonne)]
            res, saisi = _dont_nul('2056', ligne, self.feuilles[(case, colonne)][0], None, self.saisis, meres=(mere,),
                                   etats_meres=[SERVI if _arrondi_cache_un_montant(triplet[0]) else triplet[0].etat])
            impose = False
            if saisi:
                valeur = triplet[0].valeur_centimes
                if res.valeur_centimes < 0 or (valeur is not None and res.valeur_centimes > valeur):
                    motif = f"case 2056 {case} : part « dont » négative ou supérieure à sa case mère ({mere}) : à reclasser"
                    res, impose = replace(res, etat=INCERTAIN, avertissements=res.avertissements + (motif,)), True
                    _signaler(self.avertissements, [motif])
            degre, reserves = _degre_feuille('2056', ligne, res, saisi, impose)
            poses[(case, colonne)] = (res, degre, reserves)

    def _degre_des_totaux_prouves(self, structure):
        """Documentation retirée de la version publique."""
        _, totaux = structure['2056']
        general = next(t for t in totaux.values() if len(t['membres']) == len(structure['2056'][0]))
        for role in CONTROLES_PROVISIONS:
            cle = ('2056', general[role], 'N')
            case = self.cases[cle]
            if self.prouve[role] and case.etat not in (A_SERVIR, INCERTAIN):
                self.cases[cle] = CaseLiasse(case.form, case.resultat, 'certain', case.reserves)

def _controles_arrondis_de(form, tables, cases):
    """Documentation retirée de la version publique."""
    sortie = {}
    resultats = {(k[1], k[2]): c.resultat for k, c in cases.items()}
    for ligne in tables[form].lignes:
        if ligne.mode == 'formule' and len(ligne.termes) > 1 and all(s == 1 for s, _ in ligne.termes):
            sortie[(form, ligne.case, ligne.colonne)] = controles_arrondis(
                resultats, {ligne.case: [code for _, code in ligne.termes]}, colonne=ligne.colonne)[ligne.case]
    return MappingProxyType(sortie)

def calculer_provisions(tables, entrees):
    """Documentation retirée de la version publique."""
    _controler_tables(tables, PROVISIONS)
    if not isinstance(entrees, EntreesLiasseIS):
        raise ErreurEntreesLiasse(f"entrees : un EntreesLiasseIS est attendu, reçu {type(entrees).__name__}")
    principale, variantes, somme = _variantes_annexe(_EvaluationProvisions, tables, entrees)
    controles = MappingProxyType({
        'UB-UE-UG-UJ': MappingProxyType(dict(principale.controle_mouvements['dot'])),
        'UC-UF-UH-UK': MappingProxyType(dict(principale.controle_mouvements['dim'])),
        'mouvements-2056': tuple(principale.raisons),
        'arrondis': _controles_arrondis_de('2056', tables, principale.cases),
        'couverture': tuple(principale.controle_couverture),
        'coherence-2050': MappingProxyType(dict(principale.controle_coherence))})
    return ResultatAnnexe(cases=MappingProxyType(dict(principale.cases)), controles=controles, variantes=variantes,
                          avertissements=tuple(principale.avertissements), mode_arrondi=MODE_ARRONDI_SOMME if somme else MODE_ARRONDI_BRUT)

class _EvaluationEcheances:
    """Documentation retirée de la version publique."""

    def __init__(self, tables, entrees, somme_des_cases):
        _base_evaluation(self, '2057', tables, entrees, somme_des_cases)
        table = self.table
        structure = self.structure = _structure_echeances(table)
        propres = dict(entrees.complements.get('2057', {}))
        self.saisis_immo = {c: propres.pop(c) for c in CASES_IMMO_FIN_A_SAISIR if c in propres}
        par_moteur, _ = _complements_du_formulaire('2057', table, propres, {})
        brut = calculer(table, self.balance, self.debut, (), par_moteur)
        self.feuilles = _feuilles('2057', table, brut, {}, self.hors_plan, self.soldes, entrees, self.avertissements, self.ambigus)
        _signes_anormaux_de('2057', table, self.feuilles, self.avertissements)
        self.non_ventiles, _ = _non_ventiles_de(table, self.soldes, None, PORTEE_ECHEANCES)
        brutes = totaux_du_brut(table, {k: v[0] for k, v in self.feuilles.items()})
        poses = {}
        self._immobilisations_financieres(structure, poses)
        self._creances(structure, poses, brutes)
        self._mouvements_de_comptes(structure, poses)
        self.raisons = []
        self._dettes(structure, poses)
        fusion = {**self.feuilles, **poses}
        self.exacts = totaux_du_brut(table, {k: v[0] for k, v in fusion.items()})
        triplets = _resoudre_triplets(table, fusion, self.exacts, somme_des_cases)
        self.cases = {('2057', *cle): CaseLiasse('2057', *t) for cle, t in triplets.items()}
        self._totaux_d_echeances(structure)
        self._couverture_et_coherence()

    def _creances(self, structure, poses, brutes):
        """Documentation retirée de la version publique."""
        f = self.feuilles
        compl = f[(structure['complement_creances'], 'N')]
        vv = f[(ECHEANCE_CREANCES_PLUS, 'N')]
        ligne = self.table.ligne(ECHEANCE_CREANCES_PLUS, 'N')
        total = brutes[(TOTAL_CREANCES, 'N')]
        if compl[0].etat != A_SERVIR:
            liees = [poses[(c, 'N')] for c in CASES_IMMO_FIN_PLUS_1AN if (c, 'N') in poses]
            manquantes = [t[0].case for t in liees if t[0].valeur_centimes is None]
            if manquantes:
                motif = (f"case 2057 {ECHEANCE_CREANCES_PLUS} : total à plus d'un an à renseigner, car {', '.join(manquantes)} "
                         + ("restent" if len(manquantes) > 1 else "reste") + " à renseigner")
                _signaler(self.avertissements, [motif])
                poses[(ECHEANCE_CREANCES_PLUS, 'N')] = _a_servir(vv, motif)
                return
            saisie = compl[0].valeur_centimes
            centimes = saisie + sum(t[0].valeur_centimes for t in liees)
            degre, reserves = degre_montre([(ligne.degre, ()), (compl[1], compl[2])] + [(t[1], t[2]) for t in liees])
            poses[(ECHEANCE_CREANCES_PLUS, 'N')] = _poser(vv[0], centimes, degre, reserves, ())
            if saisie < 0 or (total is not None and centimes > total):
                motif = (f"case 2057 {ECHEANCE_CREANCES_PLUS} : part à plus d'un an négative ou supérieure au total des créances : "
                         "à reclasser")
                res, degre_, reserves_ = poses[(ECHEANCE_CREANCES_PLUS, 'N')]
                poses[(ECHEANCE_CREANCES_PLUS, 'N')] = (_marquer_incertain(res, motif), 'incertain', reserves_)
                _signaler(self.avertissements, [motif])
        elif total == 0 and self._brut_nul(TOTAL_CREANCES):
            poses[(ECHEANCE_CREANCES_PLUS, 'N')] = _poser_zero(vv[0], ligne.degre, "total des créances nul : échéances nulles "
                                                               "(ÉCHÉANCES-CRÉANCES)")
        else:
            motif = (f"complément {structure['complement_creances']} absent : part des créances à plus d'un an à renseigner "
                     "(ÉCHÉANCES-CRÉANCES)")
            _signaler(self.avertissements, [motif])
            poses[(ECHEANCE_CREANCES_PLUS, 'N')] = _a_servir(vv, motif)

    def _brut_nul(self, code):
        """Documentation retirée de la version publique."""
        ligne = self.table.ligne(code, 'N')
        return all(self.feuilles[(c, 'N')][0].etat not in (A_SERVIR, INCERTAIN) and not _arrondi_cache_un_montant(self.feuilles[(c, 'N')][0])
                   for _, c in ligne.termes)

    def _immobilisations_financieres(self, structure, poses):
        """Documentation retirée de la version publique."""
        for brut, cellules in structure['immo'].items():
            ligne_brut = self.feuilles[(brut, 'N')]
            saisi_du_brut = next((self.saisis_immo[c] for c in cellules if c in self.saisis_immo), None)
            for case in cellules:
                triplet, ligne = self.feuilles[(case, 'N')], self.table.ligne(case, 'N')
                saisi = self.saisis_immo.get(case)
                if not brut_s_imprime_non_nul(ligne_brut[0]) and not _nul_au_centime(ligne_brut[0]):

                    res_, degre_, reserves_ = _poser(triplet[0], 0, ligne.degre, (), ())
                    avis = f"case 2057 {case} : {brut} s'imprime 0 € (moins de 50 centimes) : part à plus d'un an posée à 0 €, sans saisie"
                    poses[(case, 'N')] = (replace(res_, etat=SERVI, avertissements=(avis,)), degre_, reserves_)
                    _signaler(self.avertissements, [avis])
                    if saisi is not None:
                        _signaler(self.avertissements, [f"case 2057 {case} : montant saisi ignoré, {brut} s'imprime 0 €"])
                elif _nul_au_centime(ligne_brut[0]):
                    poses[(case, 'N')] = _poser_zero(triplet[0], ligne.degre, f"{brut} nul : échéance nulle (ÉCHÉANCES-IMMO-FIN)")
                    if saisi is not None:
                        _signaler(self.avertissements, [f"case 2057 {case} : montant saisi ignoré, {brut} est nul"])
                elif saisi is not None:

                    poses[(case, 'N')] = _poser(triplet[0], saisi, ligne.degre, (RESERVE_COMPLEMENTS,), (TEXTE_SAISI_IMMO,))
                    brut_c = ligne_brut[0].valeur_centimes
                    if saisi < 0 or (brut_c is not None and saisi > abs(brut_c)):
                        motif = f"case 2057 {case} : part à plus d'un an négative ou supérieure au total de {brut} : à reclasser"
                        res, _degre, reserves_ = poses[(case, 'N')]
                        poses[(case, 'N')] = (_marquer_incertain(res, motif), 'incertain', reserves_)
                        _signaler(self.avertissements, [motif])
                elif saisi_du_brut is not None and ligne_brut[0].valeur_centimes is not None:

                    degre, reserves = degre_montre([(ligne.degre, ()), (ligne_brut[1], ligne_brut[2])])
                    poses[(case, 'N')] = _poser(triplet[0], ligne_brut[0].valeur_centimes - saisi_du_brut, degre,
                                                tuple(reserves) + (RESERVE_COMPLEMENTS,), ())
                    if saisi_du_brut < 0 or saisi_du_brut > abs(ligne_brut[0].valeur_centimes):
                        motif = f"case 2057 {case} : part à un an au plus négative ou supérieure au total de {brut} : à reclasser"
                        res, _degre, reserves_ = poses[(case, 'N')]
                        poses[(case, 'N')] = (_marquer_incertain(res, motif), 'incertain', reserves_)
                        _signaler(self.avertissements, [motif])
                else:
                    motif = f"{brut} non nul ou douteux : échéance à renseigner (ÉCHÉANCES-IMMO-FIN)"
                    _signaler(self.avertissements, [motif])
                    poses[(case, 'N')] = _a_servir(triplet, motif)

    def _mouvements_de_comptes(self, structure, poses):
        for (genre, prefixe), cellules in structure['mouvements'].items():
            premiere, seconde = [self.feuilles[(c, 'N')] for c in cellules]
            lignes = [self.table.ligne(c, 'N') for c in cellules]
            nom = f"MOUVEMENTS-{genre}({prefixe})"
            if not self.n1:
                motif = f"balance N-1 absente : mouvements du compte {prefixe} non vérifiables ({nom})"
                for c, t in zip(cellules, (premiere, seconde)):
                    poses[(c, 'N')] = _a_servir(t, motif)
                continue
            if genre == 'PRÊTS':
                presents = _non_nuls_par_couple(self.soldes, (prefixe,))
                presents.update({c: v for c, v in _non_nuls_par_couple(self.soldes_n1, (prefixe,)).items() if c not in presents})
                for c, t, l in zip(cellules, (premiere, seconde), lignes):
                    if presents:
                        motif = f"compte {', '.join(presents)} : solde non nul, mouvement à renseigner ({nom})"
                        _signaler(self.avertissements, [motif])
                        poses[(c, 'N')] = _a_servir(t, motif)
                    else:
                        poses[(c, 'N')] = _poser_zero(t[0], l.degre, f"aucun solde sur le compte {prefixe} : mouvement nul ({nom})")
            else:
                self._emprunts(nom, cellules, (premiere, seconde), lignes, poses)

    def _emprunts(self, nom, cellules, triplets, lignes, poses):
        """Documentation retirée de la version publique."""
        inclus = tuple(p for code in LIGNES_EMPRUNTS for p in self.table.ligne(code, 'N').comptes_inclus if p.startswith(CLASSES_EMPRUNTS))

        def encours(soldes):
            par_compte = {}
            for (compte, _), v in soldes.items():
                if compte.startswith(inclus) and not compte.startswith(EXCLUS_EMPRUNTS):
                    par_compte[compte] = par_compte.get(compte, 0) + v
            return {c: -v for c, v in par_compte.items()}
        debut, fin = encours(self.soldes_n1), encours(self.soldes)
        variations = {c: fin.get(c, 0) - debut.get(c, 0) for c in sorted(set(debut) | set(fin))}
        hausses = {c: v for c, v in variations.items() if v > 0}
        debiteurs = sorted(c for c in variations if min(debut.get(c, 0), fin.get(c, 0)) < 0)
        if hausses:
            motif = (f"compte(s) d'emprunt en hausse entre N-1 et N ({_noms(hausses)}) : souscription ou refinancement, mouvements à renseigner "
                     f"depuis le tableau d'amortissement ({nom})")
            _signaler(self.avertissements, [motif])
            for c, t in zip(cellules, triplets):
                poses[(c, 'N')] = _a_servir(t, motif)
            return
        degres = [l.degre for l in lignes]
        signe = ()
        if debiteurs:
            signe = (f"compte(s) d'emprunt débiteur(s) ({', '.join(debiteurs)}) : montant négatif : à reclasser ({nom})",)
            _signaler(self.avertissements, signe)
            degres = ['incertain'] * 2
        baisses = -sum(v for v in variations.values() if v < 0)
        avis = (AVIS_EMPRUNTS, AVIS_AUCUN_EMPRUNT_NOUVEAU) + signe
        poses[(cellules[0], 'N')] = _poser(triplets[0][0], 0, degres[0], (), avis)
        poses[(cellules[1], 'N')] = _poser(triplets[1][0], baisses, degres[1], (), avis)

    def _dettes(self, structure, poses):
        for code, par_echeance in structure['dettes'].items():
            brut = self.feuilles[(code, 'N')]
            centimes = brut[0].valeur_centimes
            cases = [par_echeance[e] for e in ('1AN', '1A5', '5ANS')]
            lignes = [self.table.ligne(c, 'N') for c in cases]
            bases = [self.feuilles[(c, 'N')] for c in cases]
            nul = _nul_au_centime(brut[0])
            if code in structure['split']:
                plus1, plus5 = [self.feuilles[(c, 'N')] for c in structure['split'][code]]
                if centimes is None or plus1[0].etat == A_SERVIR or plus5[0].etat == A_SERVIR:
                    if nul:
                        self._poser_nuls(poses, cases, bases, lignes, f"{code} nul (ÉCHÉANCES-DETTES)")
                    else:
                        motif = (f"compléments {' et '.join(structure['split'][code])} à saisir : échéances de {code} à renseigner, jamais "
                                 "répartition inventée (ÉCHÉANCES-DETTES)")
                        self._poser_a_servir(poses, cases, bases, motif, code)
                    continue
                v1, v5 = plus1[0].valeur_centimes, plus5[0].valeur_centimes
                montants = [centimes - v1, v1 - v5, v5]
                degre, reserves = degre_montre([(lignes[0].degre, ()), (brut[1], brut[2]), (plus1[1], plus1[2]), (plus5[1], plus5[2])])
                anormal = not (0 <= v5 <= v1 <= centimes)
                motif = (f"{code} : compléments incohérents (à plus d'un an : {_eur(v1)} ; à plus de cinq ans : {_eur(v5)} ; total "
                         f"{_eur(centimes)}) : à reclasser (ÉCHÉANCES-DETTES)") if anormal else None
                for c, t, m in zip(cases, bases, montants):
                    poses[(c, 'N')] = _poser(t[0], m, 'incertain' if anormal else degre, reserves, (motif,) if anormal else ())
                if anormal:
                    _signaler(self.avertissements, [motif])
            elif code in DETTES_A_UN_AN:
                if centimes is None:
                    self._poser_a_servir(poses, cases, bases, f"{code} à renseigner : échéances à renseigner (ÉCHÉANCES-DETTES)", code)
                    continue
                degre, reserves = degre_montre([(lignes[0].degre, ()), (brut[1], brut[2])])
                supposee = (f"{code} : dette supposée à un an au plus (ÉCHÉANCES-DETTES) : à vérifier",) if centimes else ()
                for c, t, m in zip(cases, bases, (centimes, 0, 0)):
                    poses[(c, 'N')] = _poser(t[0], m, degre, reserves, supposee)
            else:
                if nul:
                    self._poser_nuls(poses, cases, bases, lignes, f"{code} nul (ÉCHÉANCES-DETTES)")
                else:
                    self._poser_a_servir(poses, cases, bases, f"{code} non nul ou à renseigner : échéances à renseigner (ÉCHÉANCES-DETTES)", code)

    def _poser_nuls(self, poses, cases, bases, lignes, message):
        for c, t, l in zip(cases, bases, lignes):
            poses[(c, 'N')] = _poser_zero(t[0], l.degre, message)

    def _poser_a_servir(self, poses, cases, bases, motif, code):
        _signaler(self.avertissements, [motif])
        self.raisons.append((code, motif))
        for c, t in zip(cases, bases):
            poses[(c, 'N')] = _a_servir(t, motif)

    def _totaux_d_echeances(self, structure):
        """Documentation retirée de la version publique."""
        termes = [(1, self.cases[('2057', par['1AN'], 'N')]) for par in structure['dettes'].values()]
        self.cases[('2057', ECHEANCE_DETTES_1AN, 'N')] = _recomposer(self.cases[('2057', ECHEANCE_DETTES_1AN, 'N')], termes, self.somme)
        self.cases[('2057', ECHEANCE_CREANCES_1AN, 'N')] = _recomposer(
            self.cases[('2057', ECHEANCE_CREANCES_1AN, 'N')],
            [(1, self.cases[('2057', TOTAL_CREANCES, 'N')]), (-1, self.cases[('2057', ECHEANCE_CREANCES_PLUS, 'N')])], self.somme)

    def _dettes_sans_ligne(self):
        """Documentation retirée de la version publique."""
        lignes = [l for l in self.table.lignes if l.mode == 'comptes']
        deja = {c for c, colonne, _ in self.non_ventiles if colonne == 'N'}
        trouves = {}
        for (compte, _), v in self.soldes.items():
            lu = any(compte.startswith(inclus) and not (exclus and compte.startswith(exclus))
                     for inclus, exclus, _ in LECTURES_2057[TOTAL_DETTES])
            if v < 0 and lu and compte not in deja and not any(_prend(l, compte, v) for l in lignes):
                trouves[compte] = trouves.get(compte, 0) + v
        return [(compte, 'N', centimes) for compte, centimes in sorted(trouves.items())]

    def _couverture_et_coherence(self):
        """Documentation retirée de la version publique."""
        marques, self.controle_couverture, self.controle_coherence = {}, [], {}
        for compte, colonne, centimes, dettes_seules in ([(c, k, m, False) for c, k, m in self.non_ventiles]
                                                         + [(c, k, m, True) for c, k, m in self._dettes_sans_ligne()]):
            motif = (f"compte {compte} ({_eur(centimes)}){'' if colonne == 'N' else ' (balance N-1)'} : compte à ventiler entre les "
                     "lignes de la 2057 : aucune ligne ne le prend (C-COUV)")
            self.controle_couverture.append(('2057', compte, colonne, centimes))
            _signaler(self.avertissements, [motif])
            cotes = []
            if compte.startswith(PORTEE_CREANCES) and not dettes_seules:
                cotes.append((TOTAL_CREANCES, ECHEANCE_CREANCES_1AN))
            if compte.startswith(PORTEE_DETTES):
                cotes.append((TOTAL_DETTES, ECHEANCE_DETTES_1AN))
            for total, echeance in cotes:
                for case in (total, echeance):
                    marques.setdefault(('2057', case, 'N'), []).append(motif)
        for total, echeance in ((TOTAL_CREANCES, ECHEANCE_CREANCES_1AN), (TOTAL_DETTES, ECHEANCE_DETTES_1AN)):
            attendu = sum(_lu_par_sens(self.soldes, *lecture) for lecture in LECTURES_2057[total])
            exact = self.exacts[(total, 'N')]
            self.controle_coherence[('2057', total, 'N')] = {'total_centimes': exact, 'soldes_centimes': attendu}
            if exact is not None and exact != attendu:
                motif = (f"total {total} de la 2057 ({_eur(exact)}) différent des lignes lues par la {'2050' if total == TOTAL_CREANCES else '2051'} "
                         f"({_eur(attendu)}) : écart de {_eur(abs(exact - attendu))} (cohérence "
                         f"{'2050' if total == TOTAL_CREANCES else '2051'})")
                _signaler(self.avertissements, [motif])
                for case in (total, echeance):
                    marques.setdefault(('2057', case, 'N'), []).append(motif)
        _appliquer_marques(self.cases, marques)

def calculer_echeances(tables, entrees):
    """Documentation retirée de la version publique."""
    _controler_tables(tables, ECHEANCES)
    if not isinstance(entrees, EntreesLiasseIS):
        raise ErreurEntreesLiasse(f"entrees : un EntreesLiasseIS est attendu, reçu {type(entrees).__name__}")
    principale, variantes, somme = _variantes_annexe(_EvaluationEcheances, tables, entrees)
    controles = MappingProxyType({
        'echeances-dettes': tuple(principale.raisons),
        'arrondis': _controles_arrondis_de('2057', tables, principale.cases),
        'couverture': tuple(principale.controle_couverture),
        'coherence-2050': MappingProxyType(dict(principale.controle_coherence))})
    return ResultatAnnexe(cases=MappingProxyType(dict(principale.cases)), controles=controles, variantes=variantes,
                          avertissements=tuple(principale.avertissements), mode_arrondi=MODE_ARRONDI_SOMME if somme else MODE_ARRONDI_BRUT)
