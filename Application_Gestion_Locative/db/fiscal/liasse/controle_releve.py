"""Documentation retirée de la version publique."""
from dataclasses import dataclass
from types import MappingProxyType

from .correspondance import SansEquivalent
from .moteur import ETATS as ETATS_MOTEUR

SEUIL_ECART_CENTIMES = 100
ETATS_CONTROLE = ('concorde', 'egal_incertain', 'arrondi_du_recu', 'a_expliquer',
                  'non_comparable', 'releve_seul', 'calcul_seul', 'non_rapprochee')
RAISONS_NON_COMPARABLE = ('sans_calcul', 'portee_absente', 'case_absente', 'a_servir', 'vide',
                          'incertain_sans_valeur', 'genre')
LIBELLES_ETATS = MappingProxyType({
    'concorde': 'concorde',
    'egal_incertain': 'égal, valeur incertaine',
    'arrondi_du_recu': "écart d'arrondi",
    'a_expliquer': 'à expliquer',
    'non_comparable': 'non comparable',
    'releve_seul': 'reçue seulement',
    'calcul_seul': 'calculée seulement',
    'non_rapprochee': 'non rapprochée',
})
GENRES = ('montant', 'nombre')
NOMS_DE_PORTEE = ('immeuble', 'associé')
BORNE_PART_CALCUL_CENTIMES = 50
_ETATS_COMPARES = ('concorde', 'egal_incertain', 'arrondi_du_recu', 'a_expliquer')
_ETATS_ACCORDES = ('concorde', 'egal_incertain', 'arrondi_du_recu')
_DEGRES_INCERTAINS = ('incertain', 'a_verifier')
_TEXTES_RAISONS = MappingProxyType({
    'a_servir': 'case à servir au calcul',
    'vide': 'case vide sur le formulaire',
    'incertain_sans_valeur': 'valeur incertaine, non calculée',
})
_MOINS = '−'

class ErreurComparaison(ValueError):
    """Documentation retirée de la version publique."""

@dataclass(frozen=True)
class CaseRelevee:
    """Documentation retirée de la version publique."""
    formulaire: str
    portee: str
    code_recu: str
    colonne: str
    genre: str
    valeur: int
    libelle_lu: str = ''

@dataclass(frozen=True)
class CaseCalculee:
    """Documentation retirée de la version publique."""
    formulaire: str
    portee: str
    case: str
    colonne: str
    genre: str = 'montant'
    etat: str = 'a_servir'
    valeur_euros: object = None
    valeur_centimes: object = None
    degre: str = 'certain'
    libelle: str = ''
    raisons: tuple = ()
    termes: tuple = ()
    avertie: bool = False

    def __post_init__(self):
        if self.genre not in GENRES:
            raise ValueError(f"genre inconnu : {self.genre!r}")
        if self.etat not in ETATS_MOTEUR:
            raise ValueError(f"état de calcul inconnu : {self.etat!r}")
        for v in (self.valeur_euros, self.valeur_centimes):
            if v is not None and (isinstance(v, bool) or not isinstance(v, int)):
                raise ValueError(f"valeur calculée entière attendue, reçu {v!r}")
        if self.genre == 'nombre' and self.valeur_centimes is not None:
            raise ValueError("un nombre est porté par `valeur_euros` seul, jamais par des centimes")
        a_valeur = self.valeur is not None
        if self.etat in ('zero', 'servi') and not a_valeur:
            raise ValueError(f"une case {self.etat} porte une valeur")
        if self.etat in ('vide', 'a_servir') and a_valeur:
            raise ValueError(f"une case {self.etat} n'a pas de valeur (jamais 0)")
        object.__setattr__(self, 'portee', self.portee or '')
        object.__setattr__(self, 'raisons', tuple(self.raisons))
        object.__setattr__(self, 'termes', tuple(self.termes))

    @property
    def cle(self):
        return (self.formulaire, self.portee, self.case, self.colonne)

    @property
    def valeur(self):
        """Documentation retirée de la version publique."""
        if self.genre == 'nombre':
            return self.valeur_euros
        if self.valeur_centimes is not None:
            return self.valeur_centimes
        return None if self.valeur_euros is None else self.valeur_euros * 100

    @property
    def incertaine(self):
        return self.etat == 'incertain' or self.degre in _DEGRES_INCERTAINS or self.avertie

@dataclass(frozen=True)
class Decomposition:
    """Documentation retirée de la version publique."""
    ecart_total: object
    somme_ecarts_lignes: object
    reste: object
    part_du_recu: object
    part_du_calcul: object
    lignes_vides_comptees_zero: tuple
    lignes_en_cause: tuple
    phrase: str

@dataclass(frozen=True)
class LigneControle:
    """Documentation retirée de la version publique."""
    formulaire: str
    portee: str
    case: str
    code_recu: str
    colonne: str
    libelle: str
    genre: str
    recu: object
    calcule_euros: object
    calcule_centimes: object
    ecart_centimes: object
    etat: str
    raison_code: str
    raison: str
    degre: str
    reserve: str
    nulle: bool
    decomposition: object
    incertaine: bool = False
    avertissement: str = ''

@dataclass(frozen=True)
class ResultatControle:
    lignes: tuple
    decompte: object
    saisies: int
    comparees: int
    a_regarder: int
    calcul_seul_nuls: int
    hors_formulaire: int
    sans_valeur_des_deux_cotes: int
    verdict: str

def _entier(valeur, nom):
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise ErreurComparaison(f"{nom} : un entier est attendu, reçu {valeur!r}")
    return valeur

def classer_ecart_releve(recu, calcule_centimes, *, incertaine=False, genre='montant'):
    """Documentation retirée de la version publique."""
    if genre not in GENRES:
        raise ErreurComparaison(f"genre inconnu : {genre!r}")
    _entier(recu, 'valeur reçue')
    if calcule_centimes is None:
        raise ErreurComparaison("une valeur calculée absente ne se compare pas (jamais un 0)")
    _entier(calcule_centimes, 'valeur calculée')
    if genre == 'nombre':
        ecart = recu - calcule_centimes
        limite = 0
    else:
        ecart = recu * 100 - calcule_centimes
        limite = SEUIL_ECART_CENTIMES
    if abs(ecart) > limite:
        return 'a_expliquer', ecart
    return ('egal_incertain' if incertaine else 'concorde'), ecart

def case_depuis_resultat(formulaire, portee, resultat, termes=(), genre='montant', colonne=None, avertissements_incertains=False):
    """Documentation retirée de la version publique."""
    raisons = tuple(resultat.avertissements)
    if resultat.regle:
        raisons += (resultat.regle,)
    return CaseCalculee(
        formulaire=formulaire, portee=portee or '', case=resultat.case,
        colonne=resultat.colonne if colonne is None else colonne, genre=genre, etat=resultat.etat,
        valeur_euros=resultat.valeur_euros, valeur_centimes=resultat.valeur_centimes, degre=resultat.degre,
        libelle=resultat.libelle, raisons=raisons, termes=tuple(termes),
        avertie=bool(avertissements_incertains and resultat.avertissements))

def libelle_etat(ligne):
    """Documentation retirée de la version publique."""
    base = LIBELLES_ETATS[ligne.etat]
    if ligne.etat == 'non_comparable' and ligne.raison:
        return f"{base} : {ligne.raison}"
    return base

def _nombre_fr(n, signe=False):
    corps = f"{abs(n):,}".replace(',', ' ')
    if n < 0:
        return _MOINS + corps
    return ('+' + corps) if signe and n > 0 else corps

def _euros_fr(n):
    return f"{_nombre_fr(n)} €"

def _accord(n, singulier, pluriel):
    return f"{n} {singulier if n in (0, 1) else pluriel}"

def _euros_centimes_fr(centimes):
    euros, reste = divmod(abs(centimes), 100)
    return (_MOINS if centimes < 0 else '') + f"{euros:,}".replace(',', ' ') + f",{reste:02d} €"

def _signe(s):
    if s in (1, -1):
        return s
    raise ErreurComparaison(f"signe de terme inconnu : {s!r}")

def comparer_releve(cases_relevees, cases_calculees, correspondance, *, portees_calculees=None, motifs_de_portee=None,
                    motif_sans_calcul='', noms_de_portee=None):
    """Documentation retirée de la version publique."""
    relevees = tuple(cases_relevees)
    calculees = dict(cases_calculees)
    portees_calculees = {} if portees_calculees is None else portees_calculees
    motifs_de_portee = {} if motifs_de_portee is None else motifs_de_portee
    noms_de_portee = {} if noms_de_portee is None else noms_de_portee
    _controler_noms(relevees, calculees, portees_calculees, noms_de_portee)
    if motif_sans_calcul:
        calculees = {}
    for cle, cc in calculees.items():
        if cle != cc.cle:
            raise ErreurComparaison(f"la clé {cle!r} ne correspond pas à la case calculée {cc.cle!r}")
        if cc.portee and cc.portee not in portees_calculees.get(cc.formulaire, ()):
            raise ErreurComparaison(f"la portée {cc.portee!r} de {cc.formulaire} porte une case calculée hors des portées du calcul")

    ordre = _Ordre(relevees, calculees)
    entrees = {}
    visees = {}
    for r in relevees:
        cle = _cle_releve(r)
        if cle in entrees:
            raise ErreurComparaison(f"case du relevé en double : {cle!r}")
        if r.genre not in GENRES:
            raise ErreurComparaison(f"genre inconnu : {r.genre!r}")
        _entier(r.valeur, f"valeur reçue de {r.code_recu}")
        rapproche = correspondance.rapprocher(r.formulaire, r.code_recu, r.colonne)
        cible = None
        if rapproche is not None and not isinstance(rapproche, SansEquivalent):
            cible = (rapproche.formulaire, r.portee or '', rapproche.case, rapproche.colonne)
            if cible in visees:
                raise ErreurComparaison(f"la case calculée {cible!r} est visée par deux cases du relevé")
            visees[cible] = cle
        entrees[cle] = (r, rapproche, cible)

    ctx = _Contexte(correspondance, calculees, portees_calculees, motifs_de_portee, noms_de_portee, motif_sans_calcul,
                    entrees, visees)
    classees = {cle: ctx.classer(cle) for cle in entrees}

    lignes = []
    for cle, (r, rapproche, cible) in entrees.items():
        lignes.append((ordre.cle_releve(correspondance, r, cible), classees[cle]))
    hors_formulaire = sans_valeur = 0
    for cle, cc in calculees.items():
        if cle in visees:
            continue
        code = correspondance.code_de_la_piece(cc.formulaire, cc.case, cc.colonne)
        hors = (cc.case, cc.colonne) in correspondance.hors_formulaire(cc.formulaire)
        if hors:
            hors_formulaire += 1
            continue
        if code is None:
            raise ErreurComparaison(
                f"la case calculée {cc.case} du formulaire {cc.formulaire} n'est ni offerte à la saisie ni hors formulaire")
        if cc.valeur is None:
            sans_valeur += 1
            continue
        lignes.append((ordre.cle_calcul(correspondance, cc, code), _ligne_calcul_seul(correspondance, cc, code)))
    lignes.sort(key=lambda t: t[0])
    lignes = tuple(ligne for _, ligne in lignes)
    return _resultat(lignes, len(relevees), hors_formulaire, sans_valeur)

def _controler_noms(relevees, calculees, portees_calculees, noms_de_portee):
    for formulaire, nom in noms_de_portee.items():
        if nom not in NOMS_DE_PORTEE:
            raise ErreurComparaison(f"nom de portée inconnu pour le formulaire {formulaire} : {nom!r}")
    a_portee = {r.formulaire for r in relevees if r.portee}
    a_portee |= {cc.formulaire for cc in calculees.values() if cc.portee}
    a_portee |= {formulaire for formulaire, portees in portees_calculees.items() if any(portees)}
    for formulaire in sorted(a_portee):
        if formulaire not in noms_de_portee:
            raise ErreurComparaison(f"le formulaire {formulaire} porte une portée sans nom (immeuble, associé)")

def _cle_releve(r):
    return (r.formulaire, r.portee or '', r.code_recu, r.colonne)

class _Ordre:
    """Documentation retirée de la version publique."""

    def __init__(self, relevees, calculees):
        self.formulaires, self.portees = {}, {}
        for r in relevees:
            self.formulaires.setdefault(r.formulaire, len(self.formulaires))
            self.portees.setdefault(r.portee or '', len(self.portees))
        for cc in calculees.values():
            self.formulaires.setdefault(cc.formulaire, len(self.formulaires))
            self.portees.setdefault(cc.portee, len(self.portees))

    def _cle(self, correspondance, formulaire, portee, code, colonne):
        grille = [(c, col) for c, col, *_ in correspondance.codes_de_saisie(formulaire)]
        if (code, colonne) in grille:
            return (self.formulaires[formulaire], self.portees[portee or ''], 0, grille.index((code, colonne)), code, colonne)
        return (self.formulaires[formulaire], self.portees[portee or ''], 1, 0, code, colonne)

    def cle_releve(self, correspondance, r, cible):
        return self._cle(correspondance, r.formulaire, r.portee, r.code_recu, r.colonne)

    def cle_calcul(self, correspondance, cc, code):
        return self._cle(correspondance, cc.formulaire, cc.portee, code, cc.colonne)

class _Contexte:
    def __init__(self, correspondance, calculees, portees, motifs, noms, motif_sans_calcul, entrees, visees):
        self.corr, self.calc, self.portees, self.motifs, self.noms = correspondance, calculees, portees, motifs, noms
        self.motif_sans_calcul, self.entrees, self.visees = motif_sans_calcul, entrees, visees
        self.faites, self.en_cours = {}, set()

    def classer(self, cle):
        """Documentation retirée de la version publique."""
        if cle in self.faites:
            return self.faites[cle]
        if cle in self.en_cours:
            raise ErreurComparaison(f"termes en boucle autour de {cle!r}")
        self.en_cours.add(cle)
        try:
            self.faites[cle] = self._classer(cle)
        finally:
            self.en_cours.discard(cle)
        return self.faites[cle]

    def _classer(self, cle):
        r, rapproche, cible = self.entrees[cle]

        def ligne(etat, **champs):
            base = dict(formulaire=r.formulaire, portee=r.portee or '', case='', code_recu=r.code_recu, colonne=r.colonne,
                        libelle=r.libelle_lu, genre=r.genre, recu=r.valeur, calcule_euros=None, calcule_centimes=None,
                        ecart_centimes=None, etat=etat, raison_code='', raison='', degre='', reserve='', nulle=False,
                        decomposition=None)
            base.update(champs)
            return LigneControle(**base)

        if rapproche is None:
            return ligne('non_rapprochee')
        if isinstance(rapproche, SansEquivalent):
            return ligne('releve_seul', libelle=rapproche.libelle_recu or r.libelle_lu, reserve=rapproche.reserve)
        commun = dict(case=rapproche.case, libelle=rapproche.libelle_recu or r.libelle_lu, reserve=rapproche.reserve)
        if self.motif_sans_calcul:
            return ligne('non_comparable', raison_code='sans_calcul', raison=self.motif_sans_calcul, **commun)
        cc = self.calc.get(cible)
        if cc is None:
            code, texte = self._absente(r, rapproche, cible)
            return ligne('non_comparable', raison_code=code, raison=texte, **commun)
        commun.update(libelle=rapproche.libelle_recu or cc.libelle or r.libelle_lu, degre=cc.degre,
                      calcule_euros=cc.valeur_euros, calcule_centimes=cc.valeur if cc.genre == 'montant' else None)
        if cc.valeur is None:
            code = {'a_servir': 'a_servir', 'vide': 'vide'}.get(cc.etat, 'incertain_sans_valeur')
            texte = _TEXTES_RAISONS[code] + (f" : {cc.raisons[0]}" if cc.raisons else '')
            return ligne('non_comparable', raison_code=code, raison=texte, **commun)
        if cc.genre != r.genre:
            texte = (f"la pièce porte un {'montant' if r.genre == 'montant' else 'nombre'}, "
                     f"le calcul un {'montant' if cc.genre == 'montant' else 'nombre'}")
            return ligne('non_comparable', raison_code='genre', raison=texte, **commun)
        etat, ecart = classer_ecart_releve(r.valeur, cc.valeur, incertaine=cc.incertaine, genre=r.genre)
        raison = ''
        if cc.incertaine and etat in ('a_expliquer', 'egal_incertain'):
            raison = f"valeur calculée incertaine : {cc.raisons[0] if cc.raisons else 'degré ' + cc.degre}"
        decomposition = None
        if etat == 'a_expliquer' and r.genre == 'montant':
            etat, decomposition = self._total(cle, r, cc, ecart)

        return ligne(etat, raison=raison, ecart_centimes=ecart, decomposition=decomposition, incertaine=cc.incertaine,
                     avertissement=cc.raisons[0] if cc.avertie and cc.raisons else '', **commun)

    def _absente(self, r, rapproche, cible):
        formulaire, portee = rapproche.formulaire, cible[1]
        connues = self.portees.get(formulaire, ())
        if portee and portee not in connues:
            return 'portee_absente', f"{self._nom(formulaire, portee)} inconnu du calcul"
        autre = 'N-1' if rapproche.colonne == 'N' else 'N'
        if (formulaire, portee, rapproche.case, autre) in self.calc:
            return 'case_absente', 'case non calculée dans cette colonne'
        if not portee:
            return 'case_absente', 'case non calculée pour ce formulaire'
        texte = f"case non calculée pour cet {self._nom(formulaire, portee)}"
        motif = self.motifs.get((formulaire, portee))
        return 'case_absente', f"{texte} : {motif}" if motif else texte

    def _nom(self, formulaire, portee):
        nom = self.noms.get(formulaire)
        if not nom:
            raise ErreurComparaison(f"la portée {portee!r} du formulaire {formulaire} n'a pas de nom (immeuble, associé…)")
        return nom

    def _total(self, cle, r, cc, ecart):
        """Documentation retirée de la version publique."""
        if not cc.termes or not all(self.corr.code_de_la_piece(t[1][0], t[1][2], t[1][3]) is not None for t in cc.termes):
            return 'a_expliquer', None
        signes = [(_signe(s), tuple(k)) for s, k in cc.termes]
        impossibles, vides, a_expliquer = [], [], []
        somme_ecarts = somme_recu = somme_calcul = 0
        for s, k in signes:
            tc = self.calc.get(k)
            tr = self.visees.get(k)
            code = self._code(k, cc)
            if tc is not None and tc.genre == 'nombre':
                raise ErreurComparaison(f"le terme {code} du total {cc.case} est un nombre : un total montant ne somme que des montants")
            if tc is None:
                impossibles.append((code, f"ligne absente du calcul : {code}"))
            elif tc.valeur is None and tc.etat == 'vide':
                if tr is None:
                    vides.append(code)
                else:
                    impossibles.append((code, f"la ligne {code} est vide au calcul et porte "
                                              f"{_euros_fr(self.entrees[tr][0].valeur)} sur la pièce"))
            elif tc.valeur is None:
                impossibles.append((code, f"ligne sans valeur au calcul : {code}"))
            elif tr is None:
                impossibles.append((code, f"ligne non saisie : {code}"))
            else:
                ligne_terme = self.classer(tr)
                if ligne_terme.etat not in _ETATS_COMPARES:
                    impossibles.append((code, f"ligne non comparable : {code}"))
                    continue
                if ligne_terme.etat == 'a_expliquer':
                    a_expliquer.append((code, ligne_terme.ecart_centimes))
                recu_terme = self.entrees[tr][0].valeur
                somme_ecarts += s * ligne_terme.ecart_centimes
                somme_recu += s * recu_terme
                somme_calcul += s * tc.valeur
        total_centimes = cc.valeur
        if impossibles:
            phrase = "décomposition impossible, " + " ; ".join(texte for _, texte in impossibles)
            return 'a_expliquer', Decomposition(ecart, None, None, None, None, tuple(vides),
                                                tuple(code for code, _ in impossibles), phrase)
        reste = ecart - somme_ecarts
        part_recu = 100 * (r.valeur - somme_recu)
        part_calcul = -(total_centimes - somme_calcul)
        mentions = [f"ligne {c} vide comptée 0" for c in vides]
        phrases = []
        if a_expliquer:

            detail = ' ; '.join(f"{c} : {'+' if e > 0 else ''}{_euros_centimes_fr(e)}" for c, e in a_expliquer)
            phrases.append(f"l'écart vient de ses lignes ({detail})")
        if part_recu != 0:
            phrases.append("le total reçu n'est pas la somme de ses lignes reçues : écart de "
                           f"{_euros_fr(part_recu // 100)}")
        if abs(part_calcul) > BORNE_PART_CALCUL_CENTIMES * len(signes):
            phrases.append("le total calculé n'est pas la somme de ses lignes calculées : écart de "
                           f"{_euros_centimes_fr(-part_calcul)}")
        if phrases:
            etat = 'a_expliquer'
        else:
            phrases = ["le total reçu est la somme de ses lignes reçues ; l'écart vient de l'arrondi des lignes et du calcul"]
            etat = 'arrondi_du_recu'
        phrase = ' ; '.join(phrases + mentions)
        return etat, Decomposition(ecart, somme_ecarts, reste, part_recu, part_calcul, tuple(vides), (), phrase)

    def _code(self, k, total):
        code = self.corr.code_de_la_piece(k[0], k[2], k[3]) or k[2]
        if k[1] and k[1] != total.portee:
            return f"{code} ({k[1]})"
        return code

def _ligne_calcul_seul(correspondance, cc, code):
    rapproche = correspondance.rapprocher(cc.formulaire, code, cc.colonne)
    nulle = cc.valeur == 0
    return LigneControle(
        formulaire=cc.formulaire, portee=cc.portee, case=cc.case, code_recu=code, colonne=cc.colonne,
        libelle=cc.libelle or (rapproche.libelle_recu if rapproche is not None else ''), genre=cc.genre, recu=None,
        calcule_euros=cc.valeur_euros, calcule_centimes=cc.valeur if cc.genre == 'montant' else None,
        ecart_centimes=None, etat='calcul_seul', raison_code='', raison='', degre=cc.degre,
        reserve=rapproche.reserve if rapproche is not None else '', nulle=nulle,
        decomposition=None)

def _resultat(lignes, saisies, hors_formulaire, sans_valeur):
    decompte = {etat: 0 for etat in ETATS_CONTROLE}
    for ligne in lignes:
        decompte[ligne.etat] += 1
    comparees = sum(decompte[e] for e in _ETATS_COMPARES)
    nuls = sum(1 for ligne in lignes if ligne.etat == 'calcul_seul' and ligne.nulle)
    a_regarder = decompte['a_expliquer'] + decompte['releve_seul'] + decompte['non_rapprochee'] + decompte['calcul_seul'] - nuls
    incertaines = sum(1 for ligne in lignes if ligne.etat in _ETATS_ACCORDES and ligne.incertaine)
    verdict = _verdict(saisies, comparees, a_regarder, decompte, incertaines)
    return ResultatControle(lignes, MappingProxyType(decompte), saisies, comparees, a_regarder, nuls, hors_formulaire,
                            sans_valeur, verdict)

def _verdict(saisies, comparees, a_regarder, decompte, incertaines):
    if saisies == 0:
        return "Aucune case de la liasse reçue n'est saisie."
    non_comparables = decompte['non_comparable']
    sur = _accord(saisies, 'saisie', 'saisies')
    if non_comparables > 0:
        suite = "n'est pas comparable" if non_comparables == 1 else "ne sont pas comparables"
        texte = f"Contrôle partiel : {_accord(comparees, 'case comparée', 'cases comparées')} sur {sur} ; {non_comparables} {suite}"
        if a_regarder > 0:
            texte += f" ; {_accord(a_regarder, 'case à regarder', 'cases à regarder')}"
        return texte + '.'
    if a_regarder > 0:
        return f"{_accord(a_regarder, 'case à regarder', 'cases à regarder')} sur {sur}."
    if saisies == 1:
        texte = "La case saisie concorde avec le recalcul"
    else:
        texte = f"Les {saisies} cases saisies concordent avec le recalcul"
    if incertaines > 0:
        texte += f" (dont {incertaines} sur une valeur incertaine)"
    return texte + '.'
