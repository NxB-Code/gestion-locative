"""Documentation retirée de la version publique."""
import re
from dataclasses import dataclass
from types import MappingProxyType

from .table import SENS_PAR_SOLDE, LigneTable

ZERO, SERVI, VIDE, A_SERVIR, INCERTAIN = 'zero', 'servi', 'vide', 'a_servir', 'incertain'
ETATS = (ZERO, SERVI, VIDE, A_SERVIR, INCERTAIN)

MODE_ARRONDI_EURO = 'euro_demi_eloigne_de_zero'
MODE_ARRONDI_FORMULE = 'somme_des_cases_arrondies'
MODE_ARRONDI_IMPOSE = 'valeur_imposee'

AVERT_SANS_COMPTE = "aucun compte rattaché n'est présent dans la balance"
AVERT_BALANCE_CONTREDIT = "la balance donne"
_NUMERO_DE_COMPTE = re.compile(r'[0-9]+')

def arrondir_euro(centimes):
    """Documentation retirée de la version publique."""
    if isinstance(centimes, bool) or not isinstance(centimes, int):
        raise TypeError(f"arrondir_euro attend des centimes entiers, reçu {centimes!r}")
    euros, reste = divmod(abs(centimes), 100)
    if reste >= 50:
        euros += 1
    return euros if centimes >= 0 else -euros

@dataclass(frozen=True)
class ResultatCase:
    """Documentation retirée de la version publique."""
    case: str
    colonne: str
    valeur_euros: object
    valeur_centimes: object
    etat: str
    comptes_sources: tuple
    regle: str
    degre: str
    variante: object
    avertissements: tuple
    arrondi: object
    libelle: str = ''
    mode: str = ''

    def __post_init__(self):
        if self.etat not in ETATS:
            raise ValueError(f"état inconnu « {self.etat} »")
        for nom, v in (('valeur_euros', self.valeur_euros), ('valeur_centimes', self.valeur_centimes)):
            if isinstance(v, bool):
                raise ValueError(f"{nom} : un booléen n'est pas un montant (reçu {v!r})")
        if self.etat in (ZERO, SERVI) and not isinstance(self.valeur_euros, int):
            raise ValueError(f"une case {self.etat} porte une valeur entière (reçu {self.valeur_euros!r})")
        if self.etat in (VIDE, A_SERVIR) and (self.valeur_euros is not None or self.valeur_centimes is not None):
            raise ValueError(f"une case {self.etat} n'a pas de valeur (un vide ne devient jamais 0)")
        object.__setattr__(self, 'comptes_sources', tuple(tuple(s) for s in self.comptes_sources))
        object.__setattr__(self, 'avertissements', tuple(self.avertissements))
        object.__setattr__(self, 'arrondi', MappingProxyType(dict(self.arrondi)))

    def en_dict(self):
        """Documentation retirée de la version publique."""
        return {
            'case': self.case, 'colonne': self.colonne, 'libelle': self.libelle, 'mode': self.mode,
            'valeur_euros': self.valeur_euros, 'valeur_centimes': self.valeur_centimes, 'etat': self.etat,
            'comptes_sources': [list(s) for s in self.comptes_sources], 'regle': self.regle, 'degre': self.degre,
            'variante': self.variante, 'avertissements': list(self.avertissements), 'arrondi': dict(self.arrondi),
        }

def _montant_fr_entier(euros):
    """Documentation retirée de la version publique."""
    if isinstance(euros, bool) or not isinstance(euros, int):
        raise TypeError(f"un montant en euros entiers est attendu, reçu {euros!r}")
    corps = f"{abs(euros):,}".replace(',', ' ')
    return f"{'-' if euros < 0 else ''}{corps} €"

def case_fr(resultat):
    """Documentation retirée de la version publique."""
    if resultat is None:
        return 'à renseigner'
    if resultat.etat in (ZERO, SERVI):
        return _montant_fr_entier(resultat.valeur_euros)
    if resultat.etat == VIDE:
        return '—'
    if resultat.etat == INCERTAIN:
        return f"à vérifier ({resultat.regle})" if resultat.regle else 'à vérifier'
    return 'à renseigner'

def _normaliser(balance, nom):
    sortie = []
    for i, l in enumerate(balance):
        try:
            compte, aux, debit, credit = l
        except (TypeError, ValueError):
            raise ValueError(f"{nom}, ligne {i + 1} : (compte, compte_aux, débit, crédit) attendu, reçu {l!r}") from None
        if not isinstance(compte, str) or not compte.strip():
            raise ValueError(f"{nom}, ligne {i + 1} : numéro de compte texte non vide attendu, reçu {compte!r}")
        if not _NUMERO_DE_COMPTE.fullmatch(compte):
            raise ValueError(f"{nom}, ligne {i + 1} : numéro de compte fait de chiffres seulement attendu (aucune espace "
                             f"ni lettre, rien n'est nettoyé en silence), reçu {compte!r}")
        if aux is not None and not isinstance(aux, str):
            raise ValueError(f"{nom}, ligne {i + 1} : compte auxiliaire texte ou None attendu, reçu {aux!r}")
        for etiquette, v in (('débit', debit), ('crédit', credit)):
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                raise ValueError(f"{nom}, ligne {i + 1} : {etiquette} en centimes entiers positifs ou nuls attendu, "
                                 f"reçu {v!r}")
        if aux == '':
            aux = None
        sortie.append((compte, aux, debit, credit))
    return tuple(sortie)

def _lignes_retenues(ligne, balance):
    """Documentation retirée de la version publique."""
    visees = [(compte, aux, debit, credit) for compte, aux, debit, credit in balance
              if compte.startswith(ligne.comptes_inclus)
              and not (ligne.comptes_exclus and compte.startswith(ligne.comptes_exclus))]
    if ligne.sens in SENS_PAR_SOLDE:
        soldes = {}
        for compte, aux, debit, credit in visees:
            soldes[(compte, aux)] = soldes.get((compte, aux), 0) + debit - credit
        signe = 1 if ligne.sens == 'solde-debiteur' else -1
        retenues = [(compte, aux, signe * net) for (compte, aux), net in soldes.items() if signe * net >= 0]
    else:
        retenues = [(compte, aux, debit - credit if ligne.sens == 'debit-credit' else credit - debit)
                    for compte, aux, debit, credit in visees]
    return retenues, len(visees)

def _controler_complements(table, complements):
    """Documentation retirée de la version publique."""
    sortie = {}
    for case, valeur in dict(complements or {}).items():
        if (case, 'N') not in table or table.ligne(case, 'N').mode != 'complement':
            raise ValueError(f"complément pour la case {case!r}, qui n'est pas une case en mode complement de la table")
        if valeur is not None and (isinstance(valeur, bool) or not isinstance(valeur, int)):
            raise ValueError(f"complément de la case {case} : centimes entiers attendus (ou None = à servir), "
                             f"reçu {valeur!r}")
        sortie[case] = valeur
    return sortie

def calculer(table, balance_n, balance_n_1=None, variantes_actives=(), complements=None):
    """Documentation retirée de la version publique."""
    bal = {'N': _normaliser(balance_n, 'balance N')}
    bal['N-1'] = None if balance_n_1 is None else _normaliser(balance_n_1, 'balance N-1')
    variantes = frozenset(variantes_actives)
    complements = _controler_complements(table, complements)
    memo = {}

    def resoudre(ligne):
        cle = (ligne.case, ligne.colonne)
        if cle not in memo:
            memo[cle] = _resoudre_ligne(ligne, bal, variantes, lambda code, col: resoudre(table.ligne(code, col)),
                                        complements)
        return memo[cle]

    return {(l.case, l.colonne): resoudre(l) for l in table.lignes}

def _fabriquer(ligne, etat, euros, centimes, sources=(), avertissements=(), mode_arrondi=MODE_ARRONDI_EURO):
    ecart = None if euros is None or centimes is None else euros * 100 - centimes
    return ResultatCase(
        case=ligne.case, colonne=ligne.colonne, valeur_euros=euros, valeur_centimes=centimes, etat=etat,
        comptes_sources=sources, regle=ligne.regle, degre=ligne.degre, variante=ligne.variante or None,
        avertissements=avertissements, arrondi={'mode': mode_arrondi, 'ecart_centimes': ecart},
        libelle=ligne.libelle, mode=ligne.mode)

def _etat_par_degre(euros, degre):
    if degre in ('incertain', 'a_verifier'):
        return INCERTAIN
    return ZERO if euros == 0 else SERVI

def _resoudre_ligne(ligne, bal, variantes, citee, complements=None):
    if ligne.mode == 'forcee':
        return _forcee(ligne, bal)
    if ligne.mode == 'vide':
        return _fabriquer(ligne, VIDE, None, None)
    if ligne.variante and ligne.variante not in variantes:
        return _fabriquer(ligne, INCERTAIN, None, None, avertissements=(
            f"variante {ligne.variante} non activée : case non calculée, à vérifier ({ligne.regle})",))
    if ligne.mode == 'a_servir':
        return _fabriquer(ligne, A_SERVIR, None, None, avertissements=("case à renseigner (donnée à fournir)",))
    if ligne.mode == 'complement':
        return _complement(ligne, complements or {})
    if ligne.mode == 'formule':
        return _formule(ligne, citee)
    return _comptes(ligne, bal)

def _complement(ligne, complements):
    centimes = complements.get(ligne.case)
    if centimes is None:
        return _fabriquer(ligne, A_SERVIR, None, None, avertissements=(
            f"pièce à fournir ({ligne.source}) : case à renseigner, jamais 0",))
    euros = arrondir_euro(centimes)
    return _fabriquer(ligne, _etat_par_degre(euros, ligne.degre), euros, centimes)

def _forcee(ligne, bal):
    euros = ligne.valeur_forcee
    avertissements = []
    balance = bal[ligne.colonne]
    if ligne.comptes_inclus and balance is not None:
        retenues, nb_visees = _lignes_retenues(ligne, balance)
        if nb_visees:
            attendu = arrondir_euro(sum(r[2] for r in retenues))
            if attendu != euros:

                avertissements.append(
                    f"{AVERT_BALANCE_CONTREDIT} {_montant_fr_entier(attendu)} au lieu de "
                    f"{_montant_fr_entier(euros)} : la valeur saisie est gardée")
    return _fabriquer(ligne, _etat_par_degre(euros, ligne.degre), euros, euros * 100,
                      avertissements=avertissements, mode_arrondi=MODE_ARRONDI_IMPOSE)

def _comptes(ligne, bal):
    if not ligne.comptes_inclus:
        return _fabriquer(ligne, A_SERVIR, None, None,
                          avertissements=("aucun compte n'est rattaché à cette case dans la table",))
    balance = bal[ligne.colonne]
    if balance is None:
        return _fabriquer(ligne, A_SERVIR, None, None,
                          avertissements=("balance N-1 non fournie : case N-1 à renseigner, jamais 0",))
    retenues, nb_visees = _lignes_retenues(ligne, balance)
    centimes = sum(r[2] for r in retenues)
    euros = arrondir_euro(centimes)
    avertissements = []
    if not nb_visees:
        avertissements.append(f"{AVERT_SANS_COMPTE} (comptes rattachés : {', '.join(ligne.comptes_inclus)})")
    elif not retenues:
        cote = 'débiteur' if ligne.sens == 'solde-debiteur' else 'créditeur'
        avertissements.append(f"comptes rattachés présents dans la balance, mais aucun solde {cote} "
                              f"(comptes rattachés : {', '.join(ligne.comptes_inclus)})")
    return _fabriquer(ligne, _etat_par_degre(euros, ligne.degre), euros, centimes, sources=retenues,
                      avertissements=avertissements)

def _formule(ligne, citee):
    cites = [(signe, citee(code, ligne.colonne)) for signe, code in ligne.termes]
    return _combiner(ligne, [r for _, r in cites], [signe for signe, _ in cites])

def combiner(resultats, signes, *, case='', colonne='N', libelle='', regle='', degre='certain', variante=None):
    """Documentation retirée de la version publique."""
    resultats = list(resultats)
    signes = list(signes)
    if len(resultats) != len(signes):
        raise ValueError(f"combiner : {len(resultats)} résultats pour {len(signes)} signes")
    if any(isinstance(s, bool) or s not in (1, -1) for s in signes):
        raise ValueError(f"combiner : les signes valent +1 ou -1, reçu {signes!r}")
    ligne = LigneTable(case=case, libelle=libelle, colonne=colonne, mode='formule', comptes_inclus=(),
                       comptes_exclus=(), sens='', formule='', valeur_forcee=None, regle=regle, degre=degre,
                       source='', variante=variante or '', ligne=0)
    return _combiner(ligne, resultats, signes)

def _combiner(ligne, resultats, signes):
    cites = list(zip(signes, resultats))
    a_servir = [r.case for _, r in cites if r.etat == A_SERVIR]
    if a_servir:
        return _fabriquer(ligne, A_SERVIR, None, None, mode_arrondi=MODE_ARRONDI_FORMULE, avertissements=(
            f"la formule cite une case à renseigner : {', '.join(a_servir)}",))
    sans_valeur = [r.case for _, r in cites if r.valeur_euros is None and r.etat != VIDE]
    incertaines = [r.case for _, r in cites if r.etat == INCERTAIN]
    avertissements = []
    if incertaines:
        avertissements.append(f"la formule cite une case à vérifier : {', '.join(incertaines)}")
    for _, r in cites:
        if r.etat == VIDE:
            avertissements.append(f"case {r.case} vide comptée 0")
    if sans_valeur:
        return _fabriquer(ligne, INCERTAIN, None, None, mode_arrondi=MODE_ARRONDI_FORMULE,
                          avertissements=avertissements)
    euros = sum(signe * (r.valeur_euros or 0) for signe, r in cites)
    etat = INCERTAIN if incertaines else _etat_par_degre(euros, ligne.degre)
    return _fabriquer(ligne, etat, euros, euros * 100, avertissements=avertissements,
                      mode_arrondi=MODE_ARRONDI_FORMULE)

@dataclass(frozen=True)
class ControleArrondi:
    """Documentation retirée de la version publique."""
    groupe: str
    colonne: str
    cases: tuple
    somme_cases_arrondies: object
    arrondi_somme_brute: object
    ecart_euros: object
    cases_sans_valeur: tuple

def controles_arrondis(resultats, groupes, colonne='N'):
    """Documentation retirée de la version publique."""
    sortie = {}
    for nom, cases in groupes.items():
        rs = []
        for code in cases:
            if (code, colonne) not in resultats:
                raise KeyError(f"groupe {nom} : la case {code} (colonne {colonne}) n'existe pas dans les résultats")
            rs.append(resultats[(code, colonne)])
        sans_valeur = tuple(r.case for r in rs if r.valeur_centimes is None or r.valeur_euros is None)
        avec_valeur = [r for r in rs if r.valeur_centimes is not None and r.valeur_euros is not None]
        if not avec_valeur:
            sortie[nom] = ControleArrondi(nom, colonne, tuple(cases), None, None, None, sans_valeur)
            continue
        somme = sum(r.valeur_euros for r in avec_valeur)
        brut = arrondir_euro(sum(r.valeur_centimes for r in avec_valeur))
        sortie[nom] = ControleArrondi(nom, colonne, tuple(cases), somme, brut, somme - brut, sans_valeur)
    return sortie
