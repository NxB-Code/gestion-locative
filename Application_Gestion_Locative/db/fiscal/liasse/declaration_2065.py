"""Documentation retirée de la version publique."""
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from .annexes_is import (CASES_IMMO_FIN_A_SAISIR, brut_s_imprime_non_nul, _structure_echeances, calculer_echeances, calculer_immobilisations,
                         calculer_provisions)
from .fiscal_is import NOMBRES as NOMBRES_2058
from .fiscal_is import (CASES_SAISIES_SANS_CLOTURE_N_1, INJECTEES, VARIANTE_STOCK_RECALCULE, VARIANTE_TF_SUIT_LA_COMPTABILITE, EntreesFiscalIS, _incertain, _injecter,
                        calculer_fiscal, codes_saisis_sans_cloture, retraitement_depuis_cpt3)
from .liasse_is import CaseLiasse, ErreurEntreesLiasse, VarianteChiffree, _complements_du_formulaire, _ecarts, _signaler
from .moteur import A_SERVIR, INCERTAIN, MODE_ARRONDI_IMPOSE, SERVI, VIDE, ZERO, arrondir_euro, calculer
from .table import Table

FORMULAIRES_ASSEMBLES = ('2050', '2051', '2052', '2053', '2054', '2055', '2056', '2057', '2058-A', '2058-B', '2058-C', '2065')
TABLEAU = '2065'
NON_PRODUITS = ('2059-A', '2059-B', '2059-C', '2059-D', '2059-E', '2059-F', '2059-G', '2065-bis')
MOTIF_NON_PRODUIT = "non produit par le logiciel (renvoi R-4-2059)"

REGLAGES = ('', 'oui', 'non')
VARIANTE_TAUX_15 = 'taux-is-15'
VARIANTE_TAUX_25 = 'taux-is-25'
VARIANTE_CRL = 'crl-provisions-sans-tva'
VARIANTE_REGIME_SIMPLIFIE = 'regime-simplifie'
VARIANTES_2065 = (VARIANTE_TAUX_15, VARIANTE_TAUX_25, VARIANTE_CRL, VARIANTE_REGIME_SIMPLIFIE)

JOURS_ANNEE_COMMERCIALE = 360
JOURS_MOIS_COMMERCIAL = 30
MOIS_PAR_AN = 12
CENTIMES_PAR_EURO = 100
DERNIER_MOIS = 12
DERNIER_JOUR = 31

CASES_IDENTIFICATION = {'A-DESIGNATION': 'designation', 'A-ADRESSE': 'adresse', 'A-SIRET': 'siret'}
CASES_CES = ('F-CES-BASE', 'F-CES-CA', 'I-CTM-BASE')
CASES_TAUX = ('C1-BENEFICE-NORMAL', 'C1-BENEFICE-15')
SIGNEES = ('C3-EXONERE',)

NOMBRE_SAISI = 'G-COMPTA-INFORMATISEE'
NOMBRES_FORCES = ('R-CRL-TAUX', 'R-CRL-SEUIL', 'R-SEUIL-CES')
NOMBRES_POSES = ('EN-REGIME-RN', 'EN-REGIME-RS', 'A-DESIGNATION', 'A-ADRESSE', 'A-SIRET')
NOMBRES_VIDES = ('EN-GROUPE', 'EN-TONNAGE', 'C4-OUTRE-MER', 'I-CTM-TAUX')
CASES_NOMBRE = (NOMBRE_SAISI,) + NOMBRES_FORCES + NOMBRES_POSES + NOMBRES_VIDES
CASES_IS_EXCLUES = ('C1-BREVETS-10', 'C2-PVLT-15', 'C2-PVLT-19', 'C2-AUTRES-PV-19')
_REPORT = re.compile(r"REPORT \(= (2058-A) ([^)\s]+)\)")
_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_SIRET = re.compile(r"[0-9]{14}")

SENS_EGAL, SENS_SUPERIEUR, SENS_INFERIEUR, SENS_NON_VERIFIABLE = 'egal', 'calcule_superieur', 'calcule_inferieur', 'non_verifiable'

class ErreurEntrees2065(ErreurEntreesLiasse):
    """Documentation retirée de la version publique."""

def _jours_du_mois(annee, mois):
    if mois == 2:
        return 29 if annee % 4 == 0 and (annee % 100 != 0 or annee % 400 == 0) else 28
    return 30 if mois in (4, 6, 9, 11) else 31

def _date(nom, valeur):
    """Documentation retirée de la version publique."""
    m = _DATE.fullmatch(valeur) if isinstance(valeur, str) else None
    if not m:
        raise ErreurEntrees2065(f"{nom} : une date « AAAA-MM-JJ » est attendue, reçu {valeur!r}")
    annee, mois, jour = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not 1 <= mois <= 12 or not 1 <= jour <= _jours_du_mois(annee, mois):
        raise ErreurEntrees2065(f"{nom} : date impossible {valeur!r}")
    return annee, mois, jour

def millesime(fin):
    """Documentation retirée de la version publique."""
    annee, mois, jour = _date('fin', fin)
    return annee + 1 if (mois, jour) == (DERNIER_MOIS, DERNIER_JOUR) else annee

def _veille(annee, mois, jour):
    if jour > 1:
        return annee, mois, jour - 1
    if mois > 1:
        return annee, mois - 1, _jours_du_mois(annee, mois - 1)
    return annee - 1, DERNIER_MOIS, DERNIER_JOUR

def _rang_fin_360(annee, mois, jour):
    """Documentation retirée de la version publique."""
    if mois == 2 and jour >= 28:
        return 2 * JOURS_MOIS_COMMERCIAL
    if jour == _jours_du_mois(annee, mois):
        return mois * JOURS_MOIS_COMMERCIAL
    return (mois - 1) * JOURS_MOIS_COMMERCIAL + min(jour, JOURS_MOIS_COMMERCIAL)

def duree_360(debut, fin):
    """Documentation retirée de la version publique."""
    da, dm, dj = _date('debut', debut)
    fa, fm, fj = _date('fin', fin)
    if (fa, fm, fj) < (da, dm, dj):
        raise ErreurEntrees2065(f"exercice : la clôture {fin} précède l'ouverture {debut}")
    va, vm, vj = _veille(da, dm, dj)
    return (JOURS_ANNEE_COMMERCIALE * fa + _rang_fin_360(fa, fm, fj)) - (JOURS_ANNEE_COMMERCIALE * va + _rang_fin_360(va, vm, vj))

def _jj_mm_aaaa(valeur):
    annee, mois, jour = _date('date', valeur)
    return f"{jour:02d}/{mois:02d}/{annee:04d}"

def _entier_positif(nom, valeur):
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur <= 0:
        raise ErreurEntrees2065(f"{nom} : un entier strictement positif est attendu, reçu {valeur!r}")

@dataclass(frozen=True)
class ParametresIS:
    """Documentation retirée de la version publique."""
    taux_reduit_pct: int
    taux_normal_pct: int
    plafond_reduit_centimes: int
    plafond_ca_centimes: int

    def __post_init__(self):
        _entier_positif('taux_reduit_pct', self.taux_reduit_pct)
        _entier_positif('taux_normal_pct', self.taux_normal_pct)
        _entier_positif('plafond_reduit_centimes', self.plafond_reduit_centimes)
        _entier_positif('plafond_ca_centimes', self.plafond_ca_centimes)

@dataclass(frozen=True)
class EntreesAssemblage:
    """Documentation retirée de la version publique."""
    fiscal: object
    debut: str
    fin: str
    parametres_is: object
    capital_libere: str = ''
    loyers_soumis_tva: object = None
    identification: object = None
    deposee_le: object = None
    rectificative: object = None
    valeurs_deposees: object = None
    effet_anc_2022_06: object = None

    def __post_init__(self):
        if not isinstance(self.fiscal, EntreesFiscalIS):
            raise ErreurEntrees2065(f"fiscal : un EntreesFiscalIS est attendu, reçu {type(self.fiscal).__name__}")
        duree_360(self.debut, self.fin)
        if not isinstance(self.parametres_is, ParametresIS):
            raise ErreurEntrees2065(f"parametres_is : un ParametresIS est attendu, reçu {type(self.parametres_is).__name__}")
        if self.capital_libere not in REGLAGES:
            raise ErreurEntrees2065(f"capital_libere : « », « oui » ou « non » attendu, reçu {self.capital_libere!r}")
        if self.loyers_soumis_tva is not None and not isinstance(self.loyers_soumis_tva, bool):
            raise ErreurEntrees2065(f"loyers_soumis_tva : booléen ou None attendu, reçu {self.loyers_soumis_tva!r}")
        ident = dict(self.identification or {})
        inconnues = sorted(set(ident) - set(CASES_IDENTIFICATION.values()))
        if inconnues:
            raise ErreurEntrees2065(f"identification : clé inconnue {', '.join(inconnues)}")
        for cle, valeur in ident.items():
            if valeur is not None and not isinstance(valeur, str):
                raise ErreurEntrees2065(f"identification {cle} : un texte ou None est attendu, reçu {valeur!r}")
        object.__setattr__(self, 'identification', MappingProxyType(ident))
        if self.deposee_le is not None:
            _date('deposee_le', self.deposee_le)
        if self.effet_anc_2022_06 is not None:
            _date('effet_anc_2022_06', self.effet_anc_2022_06)
        if self.rectificative is not None and not isinstance(self.rectificative, bool):
            raise ErreurEntrees2065(f"rectificative : booléen ou None attendu, reçu {self.rectificative!r}")
        if self.deposee_le is None and self.rectificative is not None:
            raise ErreurEntrees2065("rectificative : la marque d'une déclaration déposée exige sa date de dépôt")
        deposees = {}
        for cle, valeur in dict(self.valeurs_deposees or {}).items():
            if not (isinstance(cle, tuple) and len(cle) == 2 and all(isinstance(c, str) for c in cle)):
                raise ErreurEntrees2065(f"valeurs_deposees : clé (formulaire, case) attendue, reçu {cle!r}")
            if isinstance(valeur, bool) or not isinstance(valeur, int):
                raise ErreurEntrees2065(f"valeurs_deposees {cle} : euros entiers attendus, reçu {valeur!r}")
            deposees[cle] = valeur
        object.__setattr__(self, 'valeurs_deposees', MappingProxyType(deposees))
        actives = set(self.fiscal.entrees.variantes_actives)
        if {VARIANTE_TAUX_15, VARIANTE_TAUX_25} <= actives:
            raise ErreurEntrees2065("variantes taux-is-15 et taux-is-25 : une seule peut être activée")

@dataclass(frozen=True)
class RefusLiasseIS:
    """Documentation retirée de la version publique."""
    code: str
    motif: str
    issue: str
    millesime: int

@dataclass(frozen=True)
class ResultatLiasseIS:
    """Documentation retirée de la version publique."""
    millesime: int
    debut: str
    fin: str
    cases: object
    bilan: object
    resultat: object
    immobilisations: object
    provisions: object
    echeances: object
    fiscal: object
    is_information: object
    textes: object
    non_produits: object
    statut_depot: object
    ecarts_avec_deposee: tuple
    variantes: object
    controles: object
    avertissements: tuple
    mode_arrondi: str
    nombres: frozenset = frozenset()

def _triplet(case):
    return case.resultat, case.degre, case.reserves

def _vide(base, degre, motif):
    """Documentation retirée de la version publique."""
    return (replace(base, etat=VIDE, valeur_euros=None, valeur_centimes=None, avertissements=base.avertissements + (motif,),
                    arrondi={'mode': MODE_ARRONDI_IMPOSE, 'ecart_centimes': None}), degre, ())

def _nombre(base, nombre, degre, *motifs):
    """Documentation retirée de la version publique."""
    return (replace(base, etat=SERVI if nombre else ZERO, valeur_euros=nombre, valeur_centimes=nombre * 100,
                    avertissements=base.avertissements + tuple(motifs), arrondi={'mode': MODE_ARRONDI_IMPOSE, 'ecart_centimes': 0}),
            degre, ())

def _nombre_saisi(triplet, case):
    """Documentation retirée de la version publique."""
    res, degre, reserves = triplet
    if res.valeur_centimes is None:
        return triplet
    nombre = res.valeur_centimes
    servi = (replace(res, etat=SERVI if nombre else ZERO, valeur_euros=nombre, valeur_centimes=nombre * 100,
                     arrondi={'mode': MODE_ARRONDI_IMPOSE, 'ecart_centimes': 0}), degre, reserves)
    if nombre in (0, 1):
        return servi
    return _incertain(servi, f"case {TABLEAU} {case} : 0 ou 1 attendu, reçu {nombre}")

def _milliers(euros):
    return f"{euros:,}".replace(',', ' ')

class _Evaluation2065:
    """Documentation retirée de la version publique."""

    def __init__(self, table, entrees, fiscal, duree, regime_reglage):
        self.table, self.entrees, self.fiscal, self.duree = table, entrees, fiscal, duree
        self.avertissements = []
        self.regime_reglage = regime_reglage
        compl = dict(entrees.fiscal.entrees.complements.get(TABLEAU, {}))
        par_moteur, _ = _complements_du_formulaire(TABLEAU, table, compl, {})
        brut = calculer(table, (), None, (), par_moteur)
        self.triplets = {cle: (res, res.degre, ()) for cle, res in brut.items()}
        self._signes_anormaux()
        self._nombres()
        self.informations = {}
        self._report()
        self._taux_is()
        self._regime()
        self._identification()
        self._crl()
        self._ces()
        self.cases = {(TABLEAU, case, col): CaseLiasse(TABLEAU, *t) for (case, col), t in self.triplets.items()}

    def _t(self, case):
        return self.triplets[(case, 'N')]

    def _poser(self, case, triplet):
        self.triplets[(case, 'N')] = triplet

    def _source(self, form, case):
        """Documentation retirée de la version publique."""
        cle = (form, case, 'N')
        return _triplet(self.fiscal.cases[cle] if cle in self.fiscal.cases else self.fiscal.resultat.cases[cle])

    def _signes_anormaux(self):
        """Documentation retirée de la version publique."""
        for (case, col), triplet in list(self.triplets.items()):
            res = triplet[0]
            if self.table.ligne(case, col).mode == 'complement' and case not in SIGNEES and case not in CASES_NOMBRE \
                    and res.valeur_centimes is not None and res.valeur_centimes < 0:
                motif = f"case {TABLEAU} {case} : montant négatif : à reclasser"
                self._poser(case, _incertain(triplet, motif))
                _signaler(self.avertissements, [motif])

    def _nombres(self):
        """Documentation retirée de la version publique."""
        saisi = self._t(NOMBRE_SAISI)
        nouveau = _nombre_saisi(saisi, NOMBRE_SAISI)
        self._poser(NOMBRE_SAISI, nouveau)
        _signaler(self.avertissements, [a for a in nouveau[0].avertissements if a not in saisi[0].avertissements])

    def _report(self):
        """Documentation retirée de la version publique."""
        for ligne in self.table.lignes:
            m = _REPORT.search(ligne.source)
            if not m:
                continue
            source = self._source(m.group(1), m.group(2))
            base = self._t(ligne.case)[0]
            self._poser(ligne.case, _injecter(base, source[0].valeur_centimes, [source], herite_servi=True))

    def _regle_effectif(self):
        reglage = self.regime_reglage
        actives = set(self.entrees.fiscal.entrees.variantes_actives)
        if reglage:
            for variante in (VARIANTE_TAUX_15, VARIANTE_TAUX_25):
                if variante in actives:
                    _signaler(self.avertissements, [f"variante {variante} ignorée : le réglage du contribuable l'emporte"])
            return reglage, ()
        if VARIANTE_TAUX_15 in actives:
            return 'oui', ("variante taux-is-15 activée : taux réduit supposé, réglage non renseigné",)
        if VARIANTE_TAUX_25 in actives:
            return 'non', ("variante taux-is-25 activée : taux normal supposé, réglage non renseigné",)
        return '', ()

    def _taux_is(self):
        """Documentation retirée de la version publique."""
        p = self.entrees.parametres_is
        xn = self._source('2058-A', 'XN')
        base15, basen = self._t('C1-BENEFICE-15')[0], self._t('C1-BENEFICE-NORMAL')[0]
        reglage, reserves = self._regle_effectif()
        exclues = tuple(c for c in CASES_IS_EXCLUES if self._t(c)[0].etat in (SERVI, INCERTAIN))
        if exclues:
            _signaler(self.avertissements, [f"IS d'information calculé sur XN seul : il exclut les cases servies {', '.join(exclues)} "
                                            "(plus-values et brevets taxés à part)"])
        info = {'reglage': reglage or None, 'etat': A_SERVIR, 'valeur_euros': None, 'reduit_euros': None, 'normal_euros': None,
                'exclusions': exclues}
        xn_c = xn[0].valeur_centimes
        if xn_c is None or xn[0].etat in (A_SERVIR, INCERTAIN):
            motif = "bénéfice imposable XN (2058-A) à renseigner ou à vérifier : répartition entre les taux à renseigner"
            self._poser('C1-BENEFICE-15', _injecter(base15, None, [xn], 'probable', avertissements=(motif,)))
            self._poser('C1-BENEFICE-NORMAL', _injecter(basen, None, [xn], 'probable', avertissements=(motif,)))
            self.informations['is'] = MappingProxyType(info)
            return
        xn_e = arrondir_euro(xn_c)
        if xn_e <= 0:
            self._poser('C1-BENEFICE-15', _injecter(base15, 0, [xn], 'certain'))
            self._poser('C1-BENEFICE-NORMAL', _injecter(basen, 0, [xn], 'certain'))
            info.update(etat=ZERO, valeur_euros=0, reduit_euros=0, normal_euros=0)
            self.informations['is'] = MappingProxyType(info)
            return
        if not reglage:
            motif = ("réglage « capital entièrement libéré et détenu à 75 % au moins par des personnes physiques » non renseigné : "
                     "répartition entre les taux à renseigner (variantes taux-is-15 et taux-is-25)")
            self._poser('C1-BENEFICE-15', _injecter(base15, None, [xn], 'probable', avertissements=(motif,)))
            self._poser('C1-BENEFICE-NORMAL', _injecter(basen, None, [xn], 'probable', avertissements=(motif,)))
            _signaler(self.avertissements, [motif])
            self.informations['is'] = MappingProxyType(info)
            return
        sources = [xn]
        reduit = 0
        if reglage == 'oui':
            fl = self._source('2052', 'FL')
            sources.append(fl)
            if fl[0].valeur_centimes is None:
                reduit = None
            elif fl[0].valeur_centimes * JOURS_ANNEE_COMMERCIALE <= p.plafond_ca_centimes * self.duree:
                plafond = p.plafond_reduit_centimes * self.duree // (JOURS_ANNEE_COMMERCIALE * CENTIMES_PAR_EURO)
                reduit = min(xn_e, plafond)
        if reduit is None:
            motif = "chiffre d'affaires FL à renseigner : répartition entre les taux à renseigner"
            self._poser('C1-BENEFICE-15', _injecter(base15, None, sources, 'probable', reserves, (motif,)))
            self._poser('C1-BENEFICE-NORMAL', _injecter(basen, None, sources, 'probable', reserves, (motif,)))
            self.informations['is'] = MappingProxyType(info)
            return
        normal = xn_e - reduit
        self._poser('C1-BENEFICE-15', _injecter(base15, reduit * 100, sources, 'probable', reserves))
        self._poser('C1-BENEFICE-NORMAL', _injecter(basen, normal * 100, sources, 'probable', reserves))
        impot = arrondir_euro(reduit * p.taux_reduit_pct + normal * p.taux_normal_pct)
        info.update(etat=SERVI if impot else ZERO, valeur_euros=impot, reduit_euros=reduit, normal_euros=normal)
        self.informations['is'] = MappingProxyType(info)

    def _regime(self):
        """Documentation retirée de la version publique."""
        motif = "régime d'imposition à confirmer (q. 65)"
        self._poser('EN-REGIME-RN', _nombre(self._t('EN-REGIME-RN')[0], 1, 'probable', motif))
        self._poser('EN-REGIME-RS', _vide(self._t('EN-REGIME-RS')[0], 'probable', "case non cochée : régime réel normal (R-038)"))
        _signaler(self.avertissements, [motif])
        if VARIANTE_REGIME_SIMPLIFIE in set(self.entrees.fiscal.entrees.variantes_actives):
            _signaler(self.avertissements, ["variante regime-simplifie signalée, non calculée"])

    def _identification(self):
        """Documentation retirée de la version publique."""
        self.textes = {}
        for case, cle in CASES_IDENTIFICATION.items():
            texte = self.entrees.identification.get(cle)
            base = self._t(case)[0]
            if texte is None or not texte.strip():
                continue
            self.textes[case] = texte.strip()
            triplet = _nombre(base, 1, 'probable', f"texte porté par `textes` ({cle})")
            if case == 'A-SIRET' and not _SIRET.fullmatch(self.textes[case]):
                motif = "SIRET : 14 chiffres attendus"
                triplet = _incertain(triplet, motif)
                _signaler(self.avertissements, [f"case {TABLEAU} A-SIRET : {motif}"])
            self._poser(case, triplet)

    def _crl(self):
        """Documentation retirée de la version publique."""
        base = self._t('E-CRL-BASE')[0]
        seuil = self._t('R-CRL-SEUIL')[0].valeur_euros
        if self.entrees.loyers_soumis_tva is True:
            motif = ("d'après le réglage TVA de la société, loyers soumis à la TVA : contribution non due (CGI 234 nonies III 2° ; "
                     "BOI-RFPI-CTRL-20-20 §§ 70, 80, 110)")
            seuil_txt = (f"une part de recettes sans TVA du même local reste soumise à 2,5 % si l'immeuble a plus de 15 ans : le seuil de "
                         f"{_milliers(seuil)} € s'apprécie sur TOUTES les sommes du local (BOI § 20), pas sur la seule part sans TVA")
            triplet = _vide(base, 'probable', motif)
            self._poser('E-CRL-BASE', (replace(triplet[0], avertissements=triplet[0].avertissements + (seuil_txt,)),) + triplet[1:])
            _signaler(self.avertissements, [f"case {TABLEAU} E-CRL-BASE : {seuil_txt}"])
        else:
            motif = "réglage TVA de la société : loyers soumis à la TVA non établis : base à renseigner (R-040)"
            self._poser('E-CRL-BASE', (replace(base, avertissements=base.avertissements + (motif,)), 'probable', ()))

    def _ces(self):
        """Documentation retirée de la version publique."""
        seuil = self._t('R-SEUIL-CES')[0].valeur_euros
        fl = self._source('2052', 'FL')
        for case in CASES_CES:
            base = self._t(case)[0]
            if fl[0].valeur_centimes is not None and fl[0].etat != INCERTAIN \
                    and fl[0].valeur_centimes * JOURS_ANNEE_COMMERCIALE < seuil * CENTIMES_PAR_EURO * self.duree:
                motif = f"chiffre d'affaires ramené à 12 mois inférieur à {_milliers(seuil)} € : société non concernée, case vide (SEUIL-CES)"
                self._poser(case, _vide(base, 'probable', motif))
            else:
                motif = "chiffre d'affaires FL à renseigner ou à vérifier, ou au niveau du seuil : case à renseigner (SEUIL-CES)"
                self._poser(case, (replace(base, avertissements=base.avertissements + (motif,)), 'probable', ()))

def _poser_eg(cases, echeances):
    """Documentation retirée de la version publique."""
    vz = echeances.cases[('2057', 'VZ', 'N')]
    eg = cases[('2051', 'EG', 'N')]
    centimes = None if vz.valeur_euros is None else vz.valeur_euros * 100
    cases[('2051', 'EG', 'N')] = CaseLiasse('2051', *_injecter(eg.resultat, centimes, [_triplet(vz)], 'probable'))

CASES_CR = ('VV', 'UN', 'US', 'UW')
TEXTE_CR_NEGATIF = "Créances à plus d'un an : le montant est négatif ; vérifiez le classement."

def _poser_cr(cases, echeances):
    """Documentation retirée de la version publique."""
    sources = [echeances.cases[('2057', case, 'N')] for case in CASES_CR]
    vv, immobilise = sources[0], sources[1:]
    cr = cases[('2050', 'CR', 'N')]
    if any(s.valeur_euros is None for s in sources):
        centimes = None
    elif all(s.valeur_centimes is not None for s in sources):
        centimes = vv.valeur_centimes - sum(s.valeur_centimes for s in immobilise)
    else:
        centimes = (vv.valeur_euros - sum(s.valeur_euros for s in immobilise)) * 100
    negatif = centimes is not None and centimes < 0
    triplet = _injecter(cr.resultat, None if negatif else centimes, [_triplet(s) for s in sources], 'certain')
    if negatif:
        triplet = _incertain(triplet, TEXTE_CR_NEGATIF)
    cases[('2050', 'CR', 'N')] = CaseLiasse('2050', *triplet)

def _tables_du_millesime(tables, annee):
    if not isinstance(tables, Mapping) or any(isinstance(k, bool) or not isinstance(k, int) for k in tables):
        raise ErreurEntrees2065("tables : {millésime: {formulaire: Table}} attendu")
    for millesime_livre, jeu in tables.items():
        if not isinstance(jeu, Mapping):
            raise ErreurEntrees2065(f"tables : le millésime {millesime_livre} doit porter {{formulaire: Table}}, reçu {type(jeu).__name__}")
    candidates = tables.get(annee)
    if candidates is None:
        return None, RefusLiasseIS(
            'tables_indisponibles', f"tables du millésime {annee} non disponibles dans cette version du logiciel",
            "Aucune saisie ne le débloque : les tables de ce millésime viendront avec une version suivante du logiciel.", annee)
    manquantes = [f for f in FORMULAIRES_ASSEMBLES if not isinstance(candidates.get(f), Table)]
    if manquantes:
        return None, RefusLiasseIS(
            'tables_incompletes', f"tables du millésime {annee} incomplètes : {', '.join(manquantes)} manquante(s)",
            "Version du logiciel incomplète : aucune saisie ne le débloque, à signaler à l'éditeur.", annee)
    return candidates, None

def _statut_depot(entrees):
    if entrees.deposee_le is None:
        return MappingProxyType({'deposee': False, 'deposee_le': None, 'rectificative': None,
                                 'libelle': "liasse calculée par le logiciel, aucun dépôt enregistré"})
    date = _jj_mm_aaaa(entrees.deposee_le)
    marque = "déclaration rectificative" if entrees.rectificative else "déclaration"
    return MappingProxyType({'deposee': True, 'deposee_le': entrees.deposee_le, 'rectificative': bool(entrees.rectificative),
                             'libelle': f"recalcul de contrôle, {marque} déposée le {date}"})

def _nombres_de_la_liasse():
    """Documentation retirée de la version publique."""
    sortie = {(TABLEAU, case) for case in CASES_NOMBRE}
    for form, codes in NOMBRES_2058.items():
        sortie |= {(form, case) for case in codes}
    return frozenset(sortie)

class NombresLiasse(frozenset):
    """Documentation retirée de la version publique."""
    sans_cloture_n_1 = False
    immo_fin_a_saisir = ()

def _nombres_avec_cloture(entrees_liasse, echeances=None, jeu=None):
    """Documentation retirée de la version publique."""
    nombres = NombresLiasse(_nombres_de_la_liasse())
    nombres.sans_cloture_n_1 = entrees_liasse.balance_n_1 is None
    if echeances is not None and jeu is not None and '2057' in jeu:
        offertes = []
        for brut, cellules in _structure_echeances(jeu['2057'])['immo'].items():
            for case in cellules:
                cible = echeances.cases.get(('2057', brut, 'N'))
                if case in CASES_IMMO_FIN_A_SAISIR and cible is not None and brut_s_imprime_non_nul(cible):
                    offertes.append(case)
        nombres.immo_fin_a_saisir = tuple(sorted(offertes))
    return nombres

def _ecarts_deposee(cases, valeurs):
    """Documentation retirée de la version publique."""
    nombres = _nombres_de_la_liasse()
    sortie = []
    for (form, case), depose in sorted(valeurs.items()):
        cle = (form, case, 'N')
        nombre = (form, case) in nombres
        calcule = cases[cle].valeur_euros if cle in cases else None
        entree = {'form': form, 'case': case, 'nature': 'nombre' if nombre else 'montant', 'depose_euros': None if nombre else depose,
                  'calcule_euros': None, 'ecart_euros': None, 'depose_nombre': depose if nombre else None, 'calcule_nombre': None,
                  'ecart_nombre': None, 'sens': SENS_NON_VERIFIABLE}
        if calcule is not None:
            ecart = calcule - depose
            entree['sens'] = SENS_EGAL if ecart == 0 else (SENS_SUPERIEUR if ecart > 0 else SENS_INFERIEUR)
            if nombre:
                entree.update(calcule_nombre=calcule, ecart_nombre=ecart)
            else:
                entree.update(calcule_euros=calcule, ecart_euros=ecart)
        sortie.append(MappingProxyType(entree))
    return tuple(sortie)

def _variantes_taux(table, entrees, fiscal, duree, defaut):
    """Documentation retirée de la version publique."""
    sortie, impots = {}, {}
    actives = set(entrees.fiscal.entrees.variantes_actives)
    for identifiant, reglage in ((VARIANTE_TAUX_15, 'oui'), (VARIANTE_TAUX_25, 'non')):
        ev = _Evaluation2065(table, entrees, fiscal, duree, reglage)
        cases = {k: v for k, v in ev.cases.items() if k[1] in CASES_TAUX}
        sortie[identifiant] = VarianteChiffree(identifiant, identifiant in actives, MappingProxyType(cases),
                                               MappingProxyType(_ecarts({k: defaut.cases[k] for k in cases}, cases)))
        impots[identifiant] = ev.informations['is']['valeur_euros']
    return sortie, impots

def _variante_crl(defaut, actives):
    """Documentation retirée de la version publique."""
    base = defaut.triplets[('R-CRL-BASE-SANS-TVA', 'N')][0]
    taux = defaut.triplets[('R-CRL-TAUX', 'N')][0].valeur_euros
    seuil = defaut.triplets[('R-CRL-SEUIL', 'N')][0].valeur_euros
    if base.valeur_centimes is None or base.etat == INCERTAIN:
        return VarianteChiffree(VARIANTE_CRL, VARIANTE_CRL in actives, MappingProxyType({}), MappingProxyType({})), None
    contribution = arrondir_euro(base.valeur_centimes * taux // 10000)
    cible = defaut.triplets[('E-CRL-BASE', 'N')]
    res = replace(cible[0], etat=SERVI if base.valeur_euros else ZERO, valeur_euros=base.valeur_euros,
                  valeur_centimes=base.valeur_centimes,
                  avertissements=cible[0].avertissements + ("variante : information, jamais servie dans la case (R-040)",),
                  arrondi={'mode': MODE_ARRONDI_IMPOSE, 'ecart_centimes': base.valeur_euros * 100 - base.valeur_centimes})
    cle = (TABLEAU, 'E-CRL-BASE', 'N')
    case_variante = CaseLiasse(TABLEAU, res, 'probable', ())
    ecarts = {cle: (None, base.valeur_euros)}
    info = MappingProxyType({'base_euros': base.valeur_euros, 'contribution_euros': contribution, 'seuil_par_local_euros': seuil,
                             'sous_le_seuil': base.valeur_centimes <= seuil * CENTIMES_PAR_EURO,
                             'avertissement': "le seuil par local s'apprécie sur toutes les sommes du local, pas sur la seule base"})
    return VarianteChiffree(VARIANTE_CRL, VARIANTE_CRL in actives, MappingProxyType({cle: case_variante}), MappingProxyType(ecarts)), info

def calculer_liasse_is(tables, entrees):
    """Documentation retirée de la version publique."""
    if not isinstance(entrees, EntreesAssemblage):
        raise ErreurEntrees2065(f"entrees : un EntreesAssemblage est attendu, reçu {type(entrees).__name__}")
    annee = millesime(entrees.fin)
    jeu, refus = _tables_du_millesime(tables, annee)
    if refus is not None:
        return refus
    duree = duree_360(entrees.debut, entrees.fin)
    fiscal = calculer_fiscal(jeu, entrees.fiscal)
    e = entrees.fiscal.entrees
    immobilisations = calculer_immobilisations(jeu, e)
    provisions = calculer_provisions(jeu, e)
    echeances = calculer_echeances(jeu, e)
    cases = dict(fiscal.resultat.bilan.cases)
    for source in (fiscal.resultat.cases, immobilisations.cases, provisions.cases, echeances.cases, fiscal.cases):
        cases.update(source)
    _poser_eg(cases, echeances)
    _poser_cr(cases, echeances)
    cle_eg, cle_cr = ('2051', 'EG', 'N'), ('2050', 'CR', 'N')
    bilan = replace(fiscal.resultat.bilan, cases=MappingProxyType({**fiscal.resultat.bilan.cases, cle_eg: cases[cle_eg], cle_cr: cases[cle_cr]}))
    resultat_cr = replace(fiscal.resultat, bilan=bilan)
    fiscal_cr = replace(fiscal, resultat=resultat_cr)
    defaut = _Evaluation2065(jeu[TABLEAU], entrees, fiscal, duree, entrees.capital_libere)
    cases.update(defaut.cases)
    actives = set(e.variantes_actives)
    variantes = dict(fiscal.resultat.bilan.variantes)
    variantes.update(fiscal.variantes)
    taux, impots = _variantes_taux(jeu[TABLEAU], entrees, fiscal, duree, defaut)
    variantes.update(taux)
    variante_crl, info_crl = _variante_crl(defaut, actives)
    variantes[VARIANTE_CRL] = variante_crl
    variantes[VARIANTE_REGIME_SIMPLIFIE] = VarianteChiffree(VARIANTE_REGIME_SIMPLIFIE, VARIANTE_REGIME_SIMPLIFIE in actives,
                                                            MappingProxyType({}), MappingProxyType({}))
    is_info = dict(defaut.informations['is'])
    is_info['variantes'] = MappingProxyType(impots)
    avertissements = list(fiscal.avertissements) + list(immobilisations.avertissements) + list(provisions.avertissements) \
        + list(echeances.avertissements) + defaut.avertissements
    if duree > JOURS_ANNEE_COMMERCIALE:
        mois, reste = divmod(duree, JOURS_MOIS_COMMERCIAL)
        libelle = f"exercice de {mois} mois" if not reste else f"exercice de plus de 12 mois ({duree} jours de la convention de 360 jours)"
        texte = f"{libelle} : plafond du taux réduit proratisé"
        if entrees.effet_anc_2022_06 is not None and _date('debut', entrees.debut) < _date('effet_anc_2022_06', entrees.effet_anc_2022_06):
            texte = (f"{libelle} : plan de comptes antérieur à l'ANC 2022-06 possible sur la partie ancienne de l'exercice ; "
                     "plafond du taux réduit proratisé")
        avertissements.append(texte)
    controles = {'bilan': bilan.controles, 'resultat': resultat_cr.controles, 'fiscal': fiscal_cr.controles,
                 'immobilisations': immobilisations.controles, 'provisions': provisions.controles, 'echeances': echeances.controles,
                 'crl': info_crl}
    return ResultatLiasseIS(
        millesime=annee, debut=entrees.debut, fin=entrees.fin, cases=MappingProxyType(cases), bilan=bilan,
        resultat=resultat_cr, immobilisations=immobilisations, provisions=provisions, echeances=echeances, fiscal=fiscal_cr,
        is_information=MappingProxyType(is_info), textes=MappingProxyType(dict(defaut.textes)),
        non_produits=MappingProxyType({f: MOTIF_NON_PRODUIT for f in NON_PRODUITS}), statut_depot=_statut_depot(entrees),
        ecarts_avec_deposee=_ecarts_deposee(cases, entrees.valeurs_deposees), variantes=MappingProxyType(variantes),
        controles=MappingProxyType(controles), avertissements=tuple(avertissements), mode_arrondi=fiscal.mode_arrondi,
        nombres=_nombres_avec_cloture(e, echeances, jeu))
