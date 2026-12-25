"""Documentation retirée de la version publique."""
import re
from dataclasses import dataclass
from datetime import date, timedelta

from services import import_balance as ib
from services.refus_metier import RefusMetier

STATUTS = ('a_renseigner', 'balance_a_importer', 'dates_differentes', 'a_expliquer', 'miroir')

LIBELLES = {
    'a_renseigner': 'à renseigner',
    'balance_a_importer': 'balance à importer',
    'dates_differentes': 'dates différentes',
    'a_expliquer': 'à expliquer',
    'miroir': '✓',
}

LIBELLE_AUCUN_SOLDE = 'aucun solde des deux côtés'

ETATS = ('present', 'absent', 'aux_introuvable')
MENTIONS_ETAT = {
    'present': '',
    'absent': 'absent',
    'aux_introuvable': 'auxiliaire introuvable : solde du compte entier',
}
MENTION_AFFECTATION = 'peut inclure l\'affectation du résultat'
MENTION_DECALAGE = 'exercices décalés : comparaison indicative'

PREFIXES_EXCLUS = ('10', '11', '12')
CLASSES_ADMISES = '12345'
PREFIXES_AFFECTATION = ('455', '457')

_RE_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')

class ReglageInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, message, issue=''):
        super().__init__(('%s %s' % (message, issue)).strip())
        self.message = message
        self.issue = issue

    def __str__(self):
        return ('%s %s' % (self.message, self.issue)).strip()

class DateIllisible(ValueError):
    """Documentation retirée de la version publique."""

@dataclass(frozen=True)
class Arrete:
    """Documentation retirée de la version publique."""
    id_exercice: str
    nature: str
    date: str
    id_balance: int
    lignes: tuple = ()

@dataclass(frozen=True)
class Comparaison:
    """Documentation retirée de la version publique."""
    statut: str
    libelle: str
    solde_a: object
    etat_a: object
    solde_b: object
    etat_b: object
    ecart: object
    date_a: object
    date_b: object
    aide_saisie: str = ''
    note_affectation: bool = False

def lire_date_iso(texte):
    """Documentation retirée de la version publique."""
    if not isinstance(texte, str) or _RE_DATE.fullmatch(texte) is None:
        raise DateIllisible(texte)
    try:
        return date.fromisoformat(texte)
    except ValueError as exc:
        raise DateIllisible(texte) from exc

def date_arrete(exercice, nature):
    """Documentation retirée de la version publique."""
    debut = lire_date_iso(exercice['date_debut'])
    fin = lire_date_iso(exercice['date_fin'])
    if nature == 'cloture':
        return fin.isoformat()
    if nature == 'ouverture':
        try:
            return (debut - timedelta(days=1)).isoformat()
        except OverflowError as exc:
            raise DateIllisible(exercice['date_debut']) from exc
    raise ValueError('Nature inconnue : %r' % (nature,))

def choisir_arrete(arretes):
    """Documentation retirée de la version publique."""
    arretes = list(arretes)
    if not arretes:
        return None
    return max(arretes, key=lambda a: (a.date, 1 if a.nature == 'cloture' else 0, a.id_balance))

def date_commune(arretes_a, arretes_b):
    """Documentation retirée de la version publique."""
    communes = {a.date for a in arretes_a} & {b.date for b in arretes_b}
    return max(communes) if communes else None

def decouper_choix(valeur):
    """Documentation retirée de la version publique."""
    nature, separateur, id_exercice = (valeur or '').partition(':')
    if not separateur or nature not in ib.NATURES or not id_exercice.strip():
        return None
    return nature, id_exercice.strip()

def solde_du_compte(lignes, compte, compte_aux=''):
    """Documentation retirée de la version publique."""
    du_compte = [l for l in lignes if l.compte == compte]
    if not du_compte:
        return 0, 'absent'
    if not compte_aux:
        return sum(l.solde for l in du_compte), 'present'
    servies = [l for l in du_compte if l.compte_aux == compte_aux]
    if servies:
        return sum(l.solde for l in servies), 'present'
    return sum(l.solde for l in du_compte), 'aux_introuvable'

def statut(complet, arrete_a, arrete_b, ecart, aux_introuvable=False):
    """Documentation retirée de la version publique."""
    if not complet:
        return 'a_renseigner'
    if arrete_a is None or arrete_b is None:
        return 'balance_a_importer'
    if arrete_a.date != arrete_b.date:
        return 'dates_differentes'
    if ecart != 0 or aux_introuvable:
        return 'a_expliquer'
    return 'miroir'

def allumage(code, commune):
    """Documentation retirée de la version publique."""
    if code == 'dates_differentes':
        return 'orange' if commune else 'gris'
    return {'a_renseigner': 'info', 'balance_a_importer': 'gris', 'a_expliquer': 'rouge', 'miroir': 'aucun'}[code]

def _cote(compte, aux, arrete):
    """Documentation retirée de la version publique."""
    if not compte or arrete is None:
        return None, None
    return solde_du_compte(arrete.lignes, compte, aux)

def comparer(reglage, arrete_a, arrete_b):
    """Documentation retirée de la version publique."""
    compte_a, compte_b = reglage['compte_a'], reglage['compte_b']
    solde_a, etat_a = _cote(compte_a, reglage['compte_aux_a'], arrete_a)
    solde_b, etat_b = _cote(compte_b, reglage['compte_aux_b'], arrete_b)
    ecart = solde_a + solde_b if solde_a is not None and solde_b is not None else None
    complet = bool(compte_a) and bool(compte_b)
    code = statut(complet, arrete_a, arrete_b, ecart, 'aux_introuvable' in (etat_a, etat_b))
    libelle = LIBELLE_AUCUN_SOLDE if code == 'miroir' and (etat_a, etat_b) == ('absent', 'absent') else LIBELLES[code]
    aide = ''
    if code == 'a_renseigner':
        if not compte_a and solde_b:
            aide = 'a'
        elif not compte_b and solde_a:
            aide = 'b'
    ouverture = any(a is not None and a.nature == 'ouverture' for a in (arrete_a, arrete_b))
    note = ouverture and any(c.startswith(PREFIXES_AFFECTATION) for c in (compte_a, compte_b) if c)
    return Comparaison(statut=code, libelle=libelle, solde_a=solde_a, etat_a=etat_a, solde_b=solde_b, etat_b=etat_b,
                       ecart=ecart, date_a=arrete_a.date if arrete_a else None,
                       date_b=arrete_b.date if arrete_b else None, aide_saisie=aide, note_affectation=bool(note))

def _verifier_compte(compte, cote):
    """Documentation retirée de la version publique."""
    if not compte:
        return
    if not ib._compte_valide(compte):
        raise ReglageInvalide('Compte %s illisible « %s » : 3 à 10 chiffres attendus.' % (cote, compte),
                              'Corrigez le numéro (chiffres seulement).')
    if compte[0] not in CLASSES_ADMISES or compte.startswith(PREFIXES_EXCLUS):
        raise ReglageInvalide(
            'Le compte %s « %s » ne peut pas porter une dette ou une créance entre entités (classes 1 à 5 admises, '
            'hors 10, 11 et 12).' % (cote, compte), 'Choisissez un compte de tiers ou de bilan.')

def normaliser_reglage(soc_a, cpt_a, aux_a, soc_b, cpt_b, aux_b):
    """Documentation retirée de la version publique."""
    soc_a, soc_b = (soc_a or '').strip(), (soc_b or '').strip()
    cpt_a, cpt_b = (cpt_a or '').strip(), (cpt_b or '').strip()
    aux_a, aux_b = (aux_a or '').strip(), (aux_b or '').strip()
    if not soc_a or not soc_b:
        raise ReglageInvalide('Choisissez les deux entités.', 'Sélectionnez une entité de chaque côté.')
    if soc_a == soc_b:
        raise ReglageInvalide('Les deux côtés sont la même entité : une correspondance relie deux entités différentes.',
                              'Choisissez une autre entité de l\'un des côtés.')
    if not cpt_a and not cpt_b:
        raise ReglageInvalide('Aucun compte saisi : au moins un des deux comptes est nécessaire.',
                              'Saisissez le compte de l\'un des côtés (l\'autre peut rester à renseigner).')
    _verifier_compte(cpt_a, 'de gauche')
    _verifier_compte(cpt_b, 'de droite')
    if (aux_a and not cpt_a) or (aux_b and not cpt_b):
        raise ReglageInvalide('Un auxiliaire est saisi sans son compte.', 'Saisissez le compte, ou videz l\'auxiliaire.')
    if soc_a > soc_b:
        return soc_b, cpt_b, aux_b, soc_a, cpt_a, aux_a
    return soc_a, cpt_a, aux_a, soc_b, cpt_b, aux_b

def cotes_en_conflit(cote_1, cote_2):
    """Documentation retirée de la version publique."""
    (soc_1, cpt_1, aux_1), (soc_2, cpt_2, aux_2) = cote_1, cote_2
    return bool(cpt_1) and soc_1 == soc_2 and cpt_1 == cpt_2 and (aux_1 == aux_2 or not aux_1 or not aux_2)
