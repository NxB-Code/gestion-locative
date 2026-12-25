"""Documentation retirée de la version publique."""
import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from services.refus_metier import RefusMetier

NATURES = ('cloture', 'ouverture')
SOURCES = ('fec', 'balance_csv', 'saisie')

PREFIXES_AFFECTATION = ('110', '119', '106', '457', '120', '129')
PREFIXE_INCERTAIN = '455'

PREFIXES_RESULTAT_NON_AFFECTE = ('120', '129', '88')
TEXTE_DESTINATIONS = '110, 119, 106, 457, 120, 129 ou 88'

PREFIXES_EXPLOITANT = ('101', '108')
COMPTE_EXPLOITANT = '101/108'
TEXTE_DESTINATIONS_EXPLOITANT = '101, 108, 120, 129 ou 88'

SENS_INHABITUEL = ("Attention : sens du compte de résultat inhabituel (le 120 est le compte des bénéfices, le 129 celui des "
                   "pertes) ; à vérifier avec le cabinet.")

NB_AFFECTATIONS_MAX = 5

JOURNAUX_A_NOUVEAUX = ('AN', 'RAN', 'ANO', 'OUV')
LIBELLES_A_NOUVEAUX = ('a nouveau', 'report a nouveau')
TAILLE_MAX_FICHIER = 5 * 1024 * 1024
PLAFOND_TOTAL_CENTIMES = 2 ** 63 - 1
_ESPACES = '   '

COLONNES_FEC = ('JournalCode', 'JournalLib', 'EcritureNum', 'EcritureDate', 'CompteNum', 'CompteLib', 'CompAuxNum',
                'CompAuxLib', 'PieceRef', 'PieceDate', 'EcritureLib', 'Debit', 'Credit', 'EcritureLet', 'DateLet',
                'ValidDate', 'Montantdevise', 'Idevise')

class ImportBalanceInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

@dataclass(frozen=True)
class LigneBalance:
    """Documentation retirée de la version publique."""
    compte: str
    compte_aux: str
    libelle: str
    debit: int
    credit: int
    numero: int = 0

    @property
    def solde(self):
        """Documentation retirée de la version publique."""
        return self.debit - self.credit

    @property
    def cle(self):
        return (self.compte, self.compte_aux)

@dataclass(frozen=True)
class EcritureFec:
    """Documentation retirée de la version publique."""
    numero_ligne: int
    journal: str
    journal_lib: str
    ecriture_num: str
    date: str
    compte: str
    compte_aux: str
    libelle: str
    debit: int
    credit: int
    valid_date: str = ''

@dataclass
class ResultatLecture:
    """Documentation retirée de la version publique."""
    source: str
    encodage: str
    separateur: str
    lignes: list = field(default_factory=list)
    ecritures: list = field(default_factory=list)
    avertissements: list = field(default_factory=list)

@dataclass(frozen=True)
class ControleEquilibre:
    equilibre: bool
    total_debit: int
    total_credit: int
    ecart: int
    message: str
    ligne_en_cause: object = None
    ecriture_en_cause: object = None

@dataclass(frozen=True)
class Affectation:
    """Documentation retirée de la version publique."""
    compte: str
    montant_centimes: int
    nature: str

    @property
    def delta_solde(self):
        """Documentation retirée de la version publique."""
        return self.montant_centimes if self.nature == 'perte' else -self.montant_centimes

@dataclass(frozen=True)
class EcartCompte:
    compte: str
    compte_aux: str
    ouverture: int
    attendu: int
    ecart: int

@dataclass(frozen=True)
class ResultatComparaison:
    ecarts_bruts: list
    verdict: str
    ecarts_verdict: list
    message: str
    destination: str = ''
    sens_inhabituel: bool = False
    partage: bool = False
    comptes_partage: tuple = ()

@dataclass(frozen=True)
class ResultatBanque:
    compte: str
    solde_balance: int
    solde_releve: object
    statut: str
    ecart: int
    message: str

def euros(centimes):
    """Documentation retirée de la version publique."""
    signe = '-' if centimes < 0 else ''
    entier, decimales = divmod(abs(int(centimes)), 100)
    return '%s%s,%02d €' % (signe, '{:,}'.format(entier).replace(',', ' '), decimales)

def date_fr(iso):
    return '%s/%s/%s' % (iso[8:10], iso[5:7], iso[:4])

_RE_PLAIN = re.compile(r'([+-]?)([0-9]{1,12})(?:[.,]([0-9]{1,2}))?')
_RE_MILLIERS = re.compile(r'([+-]?)([0-9]{1,3}(?:[   ][0-9]{3})+)(?:[.,]([0-9]{1,2}))?')

def centimes_depuis_texte(texte, milliers=True):
    """Documentation retirée de la version publique."""
    brut = '' if texte is None else str(texte).strip()
    if milliers:
        brut = brut.replace('€', '').strip()
    correspondance = _RE_PLAIN.fullmatch(brut)
    if correspondance is None and milliers:
        correspondance = _RE_MILLIERS.fullmatch(brut)
    if correspondance is None:
        return None
    signe, entier, decimales = correspondance.groups()
    entier = re.sub('[%s]' % _ESPACES, '', entier)
    if len(entier) > 12:
        return None
    centimes = int(entier) * 100 + int((decimales or '0').ljust(2, '0'))
    return -centimes if signe == '-' else centimes

def _normaliser(nom):
    sans_accent = ''.join(c for c in unicodedata.normalize('NFD', str(nom or '')) if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]', '', sans_accent.lower())

def _decoder(octets):
    """Documentation retirée de la version publique."""
    if not octets:
        raise ImportBalanceInvalide("Le fichier est vide : choisissez le fichier exporté par l'outil comptable.")
    if octets[:2] in (b'\xff\xfe', b'\xfe\xff') or b'\x00' in octets:
        raise ImportBalanceInvalide(
            "Encodage non pris en charge (UTF-16 ou fichier non texte) : réexportez le fichier en UTF-8 ou en ISO-8859-15.")
    if octets[:3] == b'\xef\xbb\xbf':
        try:
            return octets[3:].decode('utf-8'), 'UTF-8 avec BOM'
        except UnicodeDecodeError:
            raise ImportBalanceInvalide(
                "Le fichier commence comme de l'UTF-8 mais contient des caractères illisibles : réexportez-le.") from None
    try:
        return octets.decode('utf-8'), 'UTF-8'
    except UnicodeDecodeError:
        return octets.decode('iso-8859-15'), 'ISO-8859-15'

def _lignes_du_texte(texte):
    """Documentation retirée de la version publique."""
    return [(i, ligne) for i, ligne in enumerate(re.split(r'\r\n|\r|\n', texte), start=1) if ligne.strip()]

def _compte_valide(texte):
    return re.fullmatch(r'[0-9]{3,10}', texte or '') is not None

def _date_fec(texte):
    """Documentation retirée de la version publique."""
    if re.fullmatch(r'[0-9]{8}', texte or '') is None:
        return None
    try:
        return date(int(texte[:4]), int(texte[4:6]), int(texte[6:])).isoformat()
    except ValueError:
        return None

_AVERTISSEMENT_NEGATIFS = ("%d montant(s) négatif(s) reporté(s) dans l'autre colonne ; les totaux diffèrent de ceux de "
                           "l'outil source (les soldes, eux, sont inchangés).")

def _separer_negatifs(debit, credit):
    """Documentation retirée de la version publique."""
    if debit >= 0 and credit >= 0:
        return debit, credit
    solde = debit - credit
    return (solde, 0) if solde >= 0 else (0, -solde)

def _separateur_fec(entete):
    """Documentation retirée de la version publique."""
    for sep, nom in (('\t', 'tabulation'), ('|', 'barre verticale')):
        if 'comptenum' in [_normaliser(c) for c in entete.split(sep)]:
            return sep, nom
    for sep in (';', ','):
        if 'comptenum' in [_normaliser(c) for c in entete.split(sep)]:
            raise ImportBalanceInvalide(
                "Séparateur « %s » non pris en charge : le FEC réglementaire utilise la tabulation ou la barre verticale. "
                "Réexportez le fichier ainsi (ou, pour une balance, choisissez l'import d'une balance)." % sep)
    lues = [c.strip() for c in re.split(r'[\t|;,]', entete) if c.strip()]
    raise ImportBalanceInvalide(
        "En-tête de FEC non reconnu : la colonne « CompteNum » est introuvable. Colonnes lues : %s." % ', '.join(lues[:25]))

def lire_fec(octets):
    """Documentation retirée de la version publique."""
    texte, encodage = _decoder(octets)
    lignes = _lignes_du_texte(texte)
    if not lignes:
        raise ImportBalanceInvalide("Le fichier ne contient aucune ligne.")
    _, entete = lignes[0]
    sep, nom_sep = _separateur_fec(entete)
    colonnes = [c.strip() for c in entete.split(sep)]
    separateur_final = bool(colonnes) and colonnes[-1] == ''
    if separateur_final:
        colonnes = colonnes[:-1]
    index = {}
    for i, c in enumerate(colonnes):
        cle = _normaliser(c)
        if cle in index:
            raise ImportBalanceInvalide("En-tête de FEC refusé : la colonne « %s » figure deux fois." % c)
        index[cle] = i
    for requis in ('ecriturenum', 'ecrituredate', 'comptenum'):
        if requis not in index:
            raise ImportBalanceInvalide(
                "En-tête de FEC incomplet : la colonne « %s » est absente. Colonnes lues : %s." % (
                    {'ecriturenum': 'EcritureNum', 'ecrituredate': 'EcritureDate', 'comptenum': 'CompteNum'}[requis],
                    ', '.join(colonnes)))
    avec_debit_credit = 'debit' in index and 'credit' in index
    avec_sens = 'montant' in index and 'sens' in index
    if not (avec_debit_credit or avec_sens):
        raise ImportBalanceInvalide(
            "En-tête de FEC incomplet : il faut les colonnes « Debit » et « Credit » (ou « Montant » et « Sens »). "
            "Colonnes lues : %s." % ', '.join(colonnes))

    def champ(parts, nom):
        i = index.get(nom)
        return parts[i].strip() if i is not None and i < len(parts) else ''

    ecritures, sans_validation, negatifs = [], 0, 0
    for numero, ligne in lignes[1:]:
        parts = ligne.split(sep)
        if separateur_final and len(parts) == len(colonnes) + 1 and parts[-1] == '':
            parts = parts[:-1]
        if len(parts) != len(colonnes):
            raise ImportBalanceInvalide(
                "Ligne %d du fichier : %d colonnes lues au lieu de %d (le séparateur apparaît-il dans un libellé ?)."
                % (numero, len(parts), len(colonnes)))
        compte = champ(parts, 'comptenum')
        if not _compte_valide(compte):
            raise ImportBalanceInvalide(
                "Ligne %d du fichier : numéro de compte illisible « %s » (3 à 10 chiffres attendus)." % (numero, compte))
        jour = _date_fec(champ(parts, 'ecrituredate'))
        if jour is None:
            raise ImportBalanceInvalide(
                "Ligne %d du fichier : date d'écriture illisible « %s » (format AAAAMMJJ attendu)."
                % (numero, champ(parts, 'ecrituredate')))
        num_ecriture = champ(parts, 'ecriturenum')
        if not num_ecriture:
            raise ImportBalanceInvalide("Ligne %d du fichier : numéro d'écriture (EcritureNum) vide." % numero)
        if avec_debit_credit:
            brut_d, brut_c = champ(parts, 'debit'), champ(parts, 'credit')
            if not brut_d and not brut_c:
                raise ImportBalanceInvalide(
                    "Ligne %d du fichier : colonnes Debit et Credit toutes deux vides (saisissez 0,00 si le montant est nul)."
                    % numero)
            debit = 0 if not brut_d else centimes_depuis_texte(brut_d, milliers=False)
            credit = 0 if not brut_c else centimes_depuis_texte(brut_c, milliers=False)
            for brut, valeur, nom in ((brut_d, debit, 'Debit'), (brut_c, credit, 'Credit')):
                if valeur is None:
                    raise ImportBalanceInvalide(
                        "Ligne %d du fichier : montant illisible « %s » (colonne %s). Il n'est pas lu comme 0 : "
                        "corrigez-le dans le fichier." % (numero, brut, nom))
        else:
            brut_m, brut_s = champ(parts, 'montant'), champ(parts, 'sens')
            montant = centimes_depuis_texte(brut_m, milliers=False)
            if montant is None:
                raise ImportBalanceInvalide(
                    "Ligne %d du fichier : montant illisible « %s » (colonne Montant). Il n'est pas lu comme 0 : "
                    "corrigez-le dans le fichier." % (numero, brut_m))
            sens = _normaliser(brut_s)
            if sens in ('d', 'debit'):
                debit, credit = montant, 0
            elif sens in ('c', 'credit'):
                debit, credit = 0, montant
            else:
                raise ImportBalanceInvalide(
                    "Ligne %d du fichier : sens illisible « %s » (D ou C attendu)." % (numero, brut_s))
        if debit < 0 or credit < 0:
            negatifs += 1
        debit, credit = _separer_negatifs(debit, credit)
        valid = champ(parts, 'validdate')
        if not valid:
            sans_validation += 1
        aux = champ(parts, 'compauxnum')
        libelle = (champ(parts, 'compauxlib') if aux else '') or champ(parts, 'comptelib') or champ(parts, 'ecriturelib')
        ecritures.append(EcritureFec(
            numero_ligne=numero, journal=champ(parts, 'journalcode'), journal_lib=champ(parts, 'journallib'),
            ecriture_num=num_ecriture, date=jour, compte=compte, compte_aux=aux, libelle=libelle,
            debit=debit, credit=credit, valid_date=valid))
    if not ecritures:
        raise ImportBalanceInvalide("Le FEC ne contient aucune écriture sous son en-tête.")
    avertissements = []
    if sans_validation:
        avertissements.append(
            "%d ligne(s) sans date de validation (ValidDate) : le FEC peut contenir des écritures non validées." % sans_validation)
    if negatifs:
        avertissements.append(_AVERTISSEMENT_NEGATIFS % negatifs)
    return ResultatLecture(source='fec', encodage=encodage, separateur=nom_sep, ecritures=ecritures,
                           avertissements=avertissements)

def ecritures_de_la_periode(ecritures, date_fin, date_debut=None):
    """Documentation retirée de la version publique."""
    return [e for e in ecritures if e.date <= date_fin and (date_debut is None or e.date >= date_debut)]

def _libelle_normalise(texte):
    """Documentation retirée de la version publique."""
    sans_accent = ''.join(c for c in unicodedata.normalize('NFD', str(texte or '')) if unicodedata.category(c) != 'Mn')
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', sans_accent.lower()).split())

def _est_a_nouveaux(ecriture):
    """Documentation retirée de la version publique."""
    if ecriture.journal.strip().upper() in JOURNAUX_A_NOUVEAUX:
        return True
    libelle = _libelle_normalise(ecriture.journal_lib)
    return any(libelle.startswith(debut) for debut in LIBELLES_A_NOUVEAUX)

def ecritures_a_nouveaux(ecritures):
    """Documentation retirée de la version publique."""
    return [e for e in ecritures if _est_a_nouveaux(e)]

def ecritures_retenues(ecritures, nature, date_debut, date_fin):
    """Documentation retirée de la version publique."""
    anterieures = sorted(e.date for e in ecritures if e.date < date_debut)
    if anterieures:
        raise ImportBalanceInvalide(
            "Ce fichier contient des écritures d'un exercice antérieur (la première est datée du %s, avant le début de "
            "l'exercice le %s) : choisissez l'exercice qui correspond au fichier." % (date_fr(anterieures[0]), date_fr(date_debut)))
    dans_l_exercice = ecritures_de_la_periode(ecritures, date_fin, date_debut)
    if not dans_l_exercice:

        premiere = min(e.date for e in ecritures) if ecritures else date_debut
        raise ImportBalanceInvalide(
            "Ce fichier ne contient aucune écriture de l'exercice du %s au %s (la première est datée du %s) : choisissez "
            "l'exercice qui correspond au fichier." % (date_fr(date_debut), date_fr(date_fin), date_fr(premiere)))
    if nature != 'ouverture':
        return dans_l_exercice
    a_nouveaux = ecritures_a_nouveaux(dans_l_exercice)
    if not a_nouveaux:
        raise ImportBalanceInvalide(
            "Ce FEC ne contient pas d'écritures d'à-nouveaux (journal AN) : impossible d'en tirer le bilan "
            "d'ouverture. Importez plutôt le bilan d'ouverture en CSV, ou saisissez-le.")
    hors_premier_jour = sorted(e.date for e in a_nouveaux if e.date != date_debut)
    if hors_premier_jour:
        raise ImportBalanceInvalide(
            "Les écritures d'à-nouveaux de ce fichier ne sont pas toutes datées du premier jour de l'exercice (%s) : "
            "l'une l'est du %s. Choisissez l'exercice qui correspond au fichier, ou importez le bilan d'ouverture en CSV."
            % (date_fr(date_debut), date_fr(hors_premier_jour[0])))
    return a_nouveaux

def balance_depuis_fec(ecritures, date_fin):
    """Documentation retirée de la version publique."""
    cumul, libelles = {}, {}
    for e in ecritures_de_la_periode(ecritures, date_fin):
        cle = (e.compte, e.compte_aux)
        d, c = cumul.get(cle, (0, 0))
        cumul[cle] = (d + e.debit, c + e.credit)
        if e.libelle and not libelles.get(cle):
            libelles[cle] = e.libelle
    return [LigneBalance(compte=cle[0], compte_aux=cle[1], libelle=libelles.get(cle, ''), debit=d, credit=c)
            for cle, (d, c) in sorted(cumul.items())]

_ALIAS_CSV = {
    'compte': {'compte', 'ncompte', 'ndecompte', 'nodecompte', 'numerodecompte', 'numcompte', 'nocompte', 'comptenum', 'numero', 'ncpt', 'numerocompte'},
    'libelle': {'libelle', 'intitule', 'designation', 'comptelib', 'nomducompte', 'intituledecompte', 'libelledecompte'},
    'debit': {'debit', 'totaldebit', 'mouvementsdebit', 'soldedebiteur', 'debiteur'},
    'credit': {'credit', 'totalcredit', 'mouvementscredit', 'soldecrediteur', 'crediteur'},
    'solde': {'solde', 'soldefinal', 'soldecompte'},
    'compte_aux': {'compteaux', 'compauxnum', 'auxiliaire', 'tiers', 'compteauxiliaire'},
}

def _roles_csv(colonnes, correspondance):
    """Documentation retirée de la version publique."""
    normalises = [_normaliser(c) for c in colonnes]
    roles = {}
    for role, nom in (correspondance or {}).items():
        cible = _normaliser(nom)
        if cible in normalises:
            roles[role] = normalises.index(cible)
    for role, alias in _ALIAS_CSV.items():
        if role in roles:
            continue
        trouvees = [i for i, n in enumerate(normalises) if n in alias and i not in roles.values()]
        if len(trouvees) > 1:
            raise ImportBalanceInvalide(
                "Ligne 1 du fichier (en-tête) : la colonne « %s » est reconnue %d fois (colonnes %s). Gardez une seule "
                "colonne par rôle (Compte, Libellé, Débit, Crédit) avant de réimporter." % (
                    colonnes[trouvees[0]], len(trouvees), ', '.join(str(i + 1) for i in trouvees)))
        if trouvees:
            roles[role] = trouvees[0]
    return roles

def lire_balance_csv(octets, correspondance=None):
    """Documentation retirée de la version publique."""
    texte, encodage = _decoder(octets)
    lignes = _lignes_du_texte(texte)
    if not lignes:
        raise ImportBalanceInvalide("Le fichier ne contient aucune ligne.")
    import csv
    _, entete = lignes[0]
    choisi = None
    for sep, nom in ((';', 'point-virgule'), ('\t', 'tabulation'), ('|', 'barre verticale'), (',', 'virgule')):
        colonnes = [c.strip() for c in next(csv.reader([entete], delimiter=sep))]
        roles = _roles_csv(colonnes, correspondance)
        if 'compte' in roles and ('solde' in roles or ('debit' in roles and 'credit' in roles)):
            choisi = (sep, nom, colonnes, roles)
            break
    if choisi is None:
        lues = [c.strip() for c in re.split(r'[;\t|,]', entete) if c.strip()]
        raise ImportBalanceInvalide(
            "En-tête de balance non reconnu. Colonnes lues : %s. Attendu : Compte, Libellé, Débit, Crédit (ou Solde)."
            % ', '.join(lues))
    sep, nom_sep, colonnes, roles = choisi
    lignes_balance, avertissements, negatifs = [], [], 0
    for numero, ligne in lignes[1:]:
        cellules = [c.strip() for c in next(csv.reader([ligne], delimiter=sep))]
        if len(cellules) != len(colonnes):
            raise ImportBalanceInvalide(
                "Ligne %d du fichier : %d colonnes lues au lieu de %d (le séparateur apparaît-il dans un libellé ou un "
                "montant ?)." % (numero, len(cellules), len(colonnes)))

        def cellule(role):
            i = roles.get(role)
            return cellules[i] if i is not None and i < len(cellules) else ''

        compte, libelle = cellule('compte'), cellule('libelle')
        if not compte:
            if libelle.lower().startswith('total'):
                avertissements.append("Ligne %d du fichier (« %s ») ignorée : ligne de total." % (numero, libelle))
                continue
            raise ImportBalanceInvalide(
                "Ligne %d du fichier : numéro de compte absent. Supprimez les lignes de titre ou de total du fichier." % numero)
        if not _compte_valide(compte):
            raise ImportBalanceInvalide(
                "Ligne %d du fichier : numéro de compte illisible « %s » (3 à 10 chiffres attendus)." % (numero, compte))
        debit, credit, negatif = _montants_ligne(numero, 'du fichier', cellule('debit'), cellule('credit'), cellule('solde'),
                                                 'solde' in roles and not ('debit' in roles and 'credit' in roles))
        negatifs += negatif
        lignes_balance.append(LigneBalance(compte=compte, compte_aux=cellule('compte_aux'), libelle=libelle,
                                           debit=debit, credit=credit, numero=numero))
    if not lignes_balance:
        raise ImportBalanceInvalide("La balance ne contient aucune ligne de compte sous son en-tête.")
    if negatifs:
        avertissements.append(_AVERTISSEMENT_NEGATIFS % negatifs)
    return ResultatLecture(source='balance_csv', encodage=encodage, separateur=nom_sep, lignes=lignes_balance,
                           avertissements=avertissements)

def _montants_ligne(numero, lieu, brut_debit, brut_credit, brut_solde, mode_solde):
    """Documentation retirée de la version publique."""
    def lire(brut, nom):
        valeur = centimes_depuis_texte(brut, milliers=True)
        if valeur is None:
            raise ImportBalanceInvalide(
                "Ligne %d %s : montant illisible « %s » (%s). Il n'est pas lu comme 0 : corrigez-le. "
                "Écrivez par exemple 1234,56 ou 1 234,56." % (numero, lieu, brut, nom))
        return valeur
    if mode_solde:
        if not brut_solde:
            raise ImportBalanceInvalide("Ligne %d %s : solde vide (saisissez 0,00 si le solde est nul)." % (numero, lieu))
        solde = lire(brut_solde, 'solde')
        return (solde, 0, 0) if solde >= 0 else (0, -solde, 0)
    if not brut_debit and not brut_credit:
        raise ImportBalanceInvalide(
            "Ligne %d %s : débit et crédit tous deux vides (saisissez 0,00 si le montant est nul)." % (numero, lieu))
    debit = 0 if not brut_debit else lire(brut_debit, 'débit')
    credit = 0 if not brut_credit else lire(brut_credit, 'crédit')
    negatif = 1 if (debit < 0 or credit < 0) else 0
    return _separer_negatifs(debit, credit) + (negatif,)

def lire_fichier(octets, correspondance=None):
    """Documentation retirée de la version publique."""
    texte, _ = _decoder(octets)
    lignes = _lignes_du_texte(texte)
    if lignes:
        entete = lignes[0][1]
        for sep in ('\t', '|', ';', ','):
            if 'comptenum' in [_normaliser(c) for c in entete.split(sep)]:
                return lire_fec(octets)
    return lire_balance_csv(octets, correspondance)

def lignes_depuis_saisie(lignes_brutes, avertissements=None):
    """Documentation retirée de la version publique."""
    resultat = []
    negatifs = 0
    for rang, brute in enumerate(lignes_brutes, start=1):
        compte, libelle, debit, credit = [('' if v is None else str(v)).strip() for v in brute]
        if not (compte or libelle or debit or credit):
            continue
        if not _compte_valide(compte):
            raise ImportBalanceInvalide(
                "Ligne %d de la saisie : numéro de compte illisible « %s » (3 à 10 chiffres attendus)." % (rang, compte))
        d, c, negatif = _montants_ligne(rang, 'de la saisie', debit, credit, '', False)
        negatifs += negatif
        resultat.append(LigneBalance(compte=compte, compte_aux='', libelle=libelle, debit=d, credit=c, numero=rang))
    if not resultat:
        raise ImportBalanceInvalide("Aucune ligne saisie : ajoutez au moins une ligne (compte, libellé, débit, crédit).")
    if negatifs and avertissements is not None:
        avertissements.append(_AVERTISSEMENT_NEGATIFS % negatifs)
    return resultat

def empreinte_lignes(lignes):
    """Documentation retirée de la version publique."""
    canonique = '\n'.join(sorted('%s|%s|%s|%d|%d' % (l.compte, l.compte_aux, l.libelle, l.debit, l.credit) for l in lignes))
    return hashlib.sha256(canonique.encode('utf-8')).hexdigest()

SEUIL_LIGNE_EN_CAUSE = 100

def _ligne_en_cause(lignes, ecart):
    """Documentation retirée de la version publique."""
    for l in lignes:
        if l.solde == ecart:
            return l
    for l in lignes:
        if 2 * l.solde == ecart:
            return l
    return min(lignes, key=lambda l: abs(abs(l.solde) - abs(ecart))) if lignes else None

def controler_equilibre(balance, ecritures=None):
    """Documentation retirée de la version publique."""
    total_d = sum(l.debit for l in balance)
    total_c = sum(l.credit for l in balance)
    if total_d > PLAFOND_TOTAL_CENTIMES or total_c > PLAFOND_TOTAL_CENTIMES:
        raise ImportBalanceInvalide(
            "Les totaux de cette balance dépassent ce que le logiciel sait enregistrer (%s de débits, %s de crédits) : "
            "un montant du fichier ou de la saisie est sûrement faux. Vérifiez-les." % (euros(total_d), euros(total_c)))
    if ecritures:

        par_ecriture = {}
        for e in ecritures:
            cle = (e.journal, e.ecriture_num, e.date)
            d, c, premiere = par_ecriture.get(cle, (0, 0, e.numero_ligne))
            par_ecriture[cle] = (d + e.debit, c + e.credit, premiere)
        for (journal, num, jour), (d, c, premiere) in par_ecriture.items():
            if d != c:
                message = ("Écriture n° %s%s du %s déséquilibrée (ligne %d du fichier) : écart de %s (débit %s, crédit %s). "
                           "Corrigez-la dans l'outil comptable, puis réexportez le fichier."
                           % (num, ' (journal %s)' % journal if journal else '', date_fr(jour), premiere,
                              euros(abs(d - c)), euros(d), euros(c)))
                return ControleEquilibre(False, total_d, total_c, total_d - total_c, message,
                                         ecriture_en_cause=(journal, num, premiere))
    if not balance:
        return ControleEquilibre(False, 0, 0, 0, "La balance est vide : aucune ligne de compte à enregistrer.")
    ecart = total_d - total_c
    if ecart == 0:
        return ControleEquilibre(True, total_d, total_c, 0,
                                 "Équilibrée : total des débits = total des crédits = %s." % euros(total_d))

    ligne = _ligne_en_cause(balance, ecart) if abs(ecart) >= SEUIL_LIGNE_EN_CAUSE else None
    ou = ''
    if ligne is not None:
        ou = " Ligne la plus probable : compte %s%s%s." % (
            ligne.compte, ' (%s)' % ligne.compte_aux if ligne.compte_aux else '',
            ', ligne %d' % ligne.numero if ligne.numero else '')
    message = ("La balance est déséquilibrée : écart de %s (total des débits %s, total des crédits %s).%s "
               "Corrigez le fichier ou la saisie." % (euros(abs(ecart)), euros(total_d), euros(total_c), ou))
    return ControleEquilibre(False, total_d, total_c, ecart, message, ligne_en_cause=ligne)

def _classe_bilan(compte):
    """Documentation retirée de la version publique."""
    return compte[:1] in ('1', '2', '3', '4', '5') or compte.startswith('88')

def _est_resultat_non_affecte(compte):
    """Documentation retirée de la version publique."""
    return compte.startswith(PREFIXES_RESULTAT_NON_AFFECTE)

def destinations_admises(personne_physique=False):
    """Documentation retirée de la version publique."""
    base = PREFIXES_EXPLOITANT if personne_physique else PREFIXES_AFFECTATION
    return base + tuple(p for p in PREFIXES_RESULTAT_NON_AFFECTE if p not in base)

def texte_destinations(personne_physique=False):
    return TEXTE_DESTINATIONS_EXPLOITANT if personne_physique else TEXTE_DESTINATIONS

def _compte_regroupe(compte, personne_physique):
    """Documentation retirée de la version publique."""
    return COMPTE_EXPLOITANT if personne_physique and compte[:3] in PREFIXES_EXPLOITANT else compte

def _soldes_par_cle(lignes, personne_physique=False):
    resultat = {}
    for l in lignes:
        if _classe_bilan(l.compte):
            cle = (_compte_regroupe(l.compte, personne_physique), '' if personne_physique and l.compte[:3] in PREFIXES_EXPLOITANT
                   else l.compte_aux)
            resultat[cle] = resultat.get(cle, 0) + l.solde
    return resultat

def _aligner(ouverture, cloture, reduire):
    """Documentation retirée de la version publique."""
    def a_des_aux(dico, compte):
        return any(c == compte and aux for (c, aux) in dico)
    def reduit(dico, comptes_aux):
        sortie = {}
        for (c, aux), v in dico.items():
            cle = (c, aux if c in comptes_aux else '')
            sortie[cle] = sortie.get(cle, 0) + v
        return sortie
    comptes = {c for (c, _) in ouverture} | {c for (c, _) in cloture}
    par_aux = {c for c in comptes if c not in reduire and a_des_aux(ouverture, c) and a_des_aux(cloture, c)}
    return reduit(ouverture, par_aux), reduit(cloture, par_aux)

def _decrire_ecarts(ecarts):
    if len(ecarts) == 1:
        e = ecarts[0]
        return "écart de %s sur le compte %s%s" % (euros(abs(e.ecart)), e.compte, ' (%s)' % e.compte_aux if e.compte_aux else '')
    return "%d comptes en écart (total %s en valeur absolue)" % (len(ecarts), euros(sum(abs(e.ecart) for e in ecarts)))

def comparer_ouverture_cloture(ouverture_n, cloture_n_1, affectation=None, personne_physique=False):
    """Documentation retirée de la version publique."""
    affectations = _liste_affectations(affectation, personne_physique)
    ouv, clo = _soldes_par_cle(ouverture_n, personne_physique), _soldes_par_cle(cloture_n_1, personne_physique)
    a_o, a_c = _aligner(ouv, clo, reduire=set())
    brut = [EcartCompte(c, aux, a_o.get((c, aux), 0), a_c.get((c, aux), 0), a_o.get((c, aux), 0) - a_c.get((c, aux), 0))
            for (c, aux) in sorted(set(a_o) | set(a_c)) if a_o.get((c, aux), 0) != a_c.get((c, aux), 0)]
    if not affectations:
        non_affecte = _hypothese_resultat_non_affecte(brut, ouv, clo, cloture_n_1)
        if non_affecte is not None:
            return non_affecte
        message = ("Les comptes de bilan de l'ouverture égalent la clôture de l'exercice précédent." if not brut else
                   "Écart brut : %s. Saisissez l'affectation du résultat pour savoir s'il s'explique." % _decrire_ecarts(brut))
        return ResultatComparaison(brut, 'non_demontrable', [], message)
    if any(a.compte[:3] == PREFIXE_INCERTAIN for a in affectations):
        reste = _verdict_apres_affectation(brut, ouv, clo, affectations).ecarts_verdict
        message = ("Résultat affecté aux comptes courants des associés (455) : règle à poser au référentiel. Le logiciel ne "
                   "conclut pas ; la question est à trancher avec le cabinet.")
        if reste:
            message += " De plus, après cette affectation : %s." % _decrire_ecarts(reste)
        return ResultatComparaison(brut, 'incertain', reste, message)
    return _verdict_apres_affectation(brut, ouv, clo, affectations)

def _liste_affectations(affectation, personne_physique=False):
    """Documentation retirée de la version publique."""
    if affectation is None:
        affectations = []
    elif isinstance(affectation, Affectation):
        affectations = [affectation]
    else:
        affectations = list(affectation)
    if len(affectations) > NB_AFFECTATIONS_MAX:
        raise ImportBalanceInvalide("Au plus %d lignes d'affectation : regroupez les comptes de destination." % NB_AFFECTATIONS_MAX)
    admis = destinations_admises(personne_physique) + (() if personne_physique else (PREFIXE_INCERTAIN,))
    resultat = []
    for a in affectations:
        if not a.compte.startswith(admis):
            raise ImportBalanceInvalide(
                "Le résultat ne peut être affecté qu'à un compte %s (compte « %s » refusé)."
                % (texte_destinations(personne_physique), a.compte))
        if a.nature not in ('perte', 'benefice') or a.montant_centimes < 0:
            raise ImportBalanceInvalide("Affectation illisible : indiquez perte ou bénéfice et un montant positif.")
        regroupe = personne_physique and a.compte[:3] in PREFIXES_EXPLOITANT
        resultat.append(Affectation(COMPTE_EXPLOITANT, a.montant_centimes, a.nature) if regroupe else a)
    return resultat

def resultat_exercice(cloture_n_1):
    """Documentation retirée de la version publique."""
    return sum(l.solde for l in cloture_n_1 if l.compte[:1] in ('6', '7') or _est_resultat_non_affecte(l.compte))

def _sens_inhabituel(affectations):
    """Documentation retirée de la version publique."""
    return any((a.compte[:3] == '129' and a.nature == 'benefice') or (a.compte[:3] == '120' and a.nature == 'perte')
               for a in affectations)

def _hypothese_resultat_non_affecte(brut, ouv, clo, cloture_n_1):
    """Documentation retirée de la version publique."""
    resultat = resultat_exercice(cloture_n_1)
    comptes_12 = sorted({c for (c, _), v in ouv.items() if _est_resultat_non_affecte(c) and v != 0})
    if resultat == 0 or not comptes_12:
        return None
    voulu = '129' if resultat > 0 else '120'
    compte = next((c for c in comptes_12 if c[:3] == voulu), comptes_12[0])
    nature = 'perte' if resultat > 0 else 'benefice'
    verdict = _verdict_apres_affectation(brut, ouv, clo, [Affectation(compte, abs(resultat), nature)])
    if verdict.verdict == 'egal':
        message = ("Égal au centime : le résultat de l'exercice précédent (%s de %s) figure au compte %s, pas encore affecté."
                   % ('perte' if resultat > 0 else 'bénéfice', euros(abs(resultat)), compte))
        if verdict.sens_inhabituel:
            message += ' ' + SENS_INHABITUEL
        return ResultatComparaison(brut, 'egal', [], message, destination=compte, sens_inhabituel=verdict.sens_inhabituel)
    return verdict

def _ecarts_apres(ouv, clo, affectations):
    """Documentation retirée de la version publique."""
    destinations = {a.compte for a in affectations}
    resultats_12 = {c for (c, _) in clo if _est_resultat_non_affecte(c)}
    b_o, b_c = _aligner(ouv, clo, reduire=destinations | resultats_12)
    attendu = dict(b_c)
    for cle in list(attendu):
        if cle[0] in resultats_12:
            attendu[cle] = 0
    for a in affectations:
        cle = (a.compte, '')
        attendu[cle] = attendu.get(cle, 0) + a.delta_solde

    ecarts = [EcartCompte(c, aux, b_o.get((c, aux), 0), attendu.get((c, aux), 0),
                          b_o.get((c, aux), 0) - attendu.get((c, aux), 0))
              for (c, aux) in sorted(set(b_o) | set(attendu)) if b_o.get((c, aux), 0) != attendu.get((c, aux), 0)]
    return ecarts

def _verdict_apres_affectation(brut, ouv, clo, affectations):
    """Documentation retirée de la version publique."""
    ecarts = _ecarts_apres(ouv, clo, affectations)
    if not ecarts:
        inhabituel = _sens_inhabituel(affectations)
        message = "Égal au centime, résultat affecté compris."
        if inhabituel:
            message += ' ' + SENS_INHABITUEL
        return ResultatComparaison(brut, 'egal', [], message, sens_inhabituel=inhabituel)
    return ResultatComparaison(brut, 'ecart', ecarts, "Après affectation du résultat : %s." % _decrire_ecarts(ecarts))

def controler_ouverture_sans_charges_ni_produits(lignes):
    """Documentation retirée de la version publique."""
    par_compte = {}
    for l in lignes:
        if l.compte[:1] in ('6', '7'):
            par_compte[l.compte] = par_compte.get(l.compte, 0) + l.solde
    non_soldes = sorted(c for c, solde in par_compte.items() if solde != 0)
    if non_soldes:
        raise ImportBalanceInvalide(
            "Un bilan d'ouverture ne porte aucun compte de charges ni de produits : importez le bilan d'ouverture "
            "(à-nouveaux) et non la clôture. Ce fichier porte %d compte(s) de classe 6 ou 7 non soldé(s), par exemple le %s."
            % (len(non_soldes), non_soldes[0]))

PREFIXES_AUTOMATIQUES = ('110', '119', '106', '457', '120', '129', '88')

def _candidats(ouverture_n, cloture_n_1, personne_physique=False, prefixes=PREFIXES_AUTOMATIQUES):
    """Documentation retirée de la version publique."""
    if personne_physique:
        return [COMPTE_EXPLOITANT]
    return sorted({l.compte for l in list(ouverture_n) + list(cloture_n_1) if l.compte.startswith(tuple(prefixes))})

def _destinations_qui_conviennent(brut, ouv, clo, candidats, resultat):
    """Documentation retirée de la version publique."""
    nature = 'perte' if resultat > 0 else 'benefice'
    return [c for c in candidats
            if _verdict_apres_affectation(brut, ouv, clo, [Affectation(c, abs(resultat), nature)]).verdict == 'egal']

def conclure_destinations(brut, destinations, hypothese=None):
    """Documentation retirée de la version publique."""
    if len(destinations) == 1:
        return ResultatComparaison(
            brut, 'egal', [], "Égal au centime : tout le résultat de l'exercice précédent est affecté au compte %s." % destinations[0],
            destination=destinations[0])
    if len(destinations) > 1:
        return ResultatComparaison(
            brut, 'a_confirmer', [], "Plusieurs comptes (%s) expliquent l'écart : à confirmer dans le détail." % ', '.join(destinations))
    if hypothese is not None:
        compte, verdict = hypothese
        return ResultatComparaison(
            brut, 'ecart', verdict.ecarts_verdict,
            "Si tout le résultat de l'exercice précédent est affecté au compte %s : %s. Aucune affectation de tout le "
            "résultat ne l'explique." % (compte, _decrire_ecarts(verdict.ecarts_verdict)))
    return ResultatComparaison(brut, 'ecart', [], "Écart brut : %s. Aucune affectation de tout le résultat ne l'explique." % _decrire_ecarts(brut))

def _hypothese_la_plus_proche(brut, ouv, clo, candidats, resultat, personne_physique):
    """Documentation retirée de la version publique."""
    nature = 'perte' if resultat > 0 else 'benefice'
    essais = list(candidats) or [COMPTE_EXPLOITANT if personne_physique else ('119000' if resultat > 0 else '110000')]
    meilleur = None
    for compte in essais:
        verdict = _verdict_apres_affectation(brut, ouv, clo, [Affectation(compte, abs(resultat), nature)])
        total = sum(abs(e.ecart) for e in verdict.ecarts_verdict)
        if meilleur is None or total < meilleur[0]:
            meilleur = (total, compte, verdict)
    return meilleur[1], meilleur[2]

def _partage_du_resultat(brut, ouv, clo, resultat):
    """Documentation retirée de la version publique."""
    sens = 1 if resultat > 0 else -1
    nature = 'perte' if resultat > 0 else 'benefice'
    par_compte = {}
    for e in _ecarts_apres(ouv, clo, []):

        if not e.compte.startswith(PREFIXES_AFFECTATION + PREFIXES_RESULTAT_NON_AFFECTE + (PREFIXE_INCERTAIN,)) \
                or e.ecart * sens <= 0:
            return None
        par_compte[e.compte] = par_compte.get(e.compte, 0) + e.ecart
    if len(par_compte) < 2 or sum(par_compte.values()) != resultat:
        return None
    affectations = [Affectation(c, abs(v), nature) for c, v in sorted(par_compte.items())]
    if _ecarts_apres(ouv, clo, affectations):
        return None
    comptes = tuple(c for c, _ in sorted(par_compte.items()))
    if any(c[:3] == PREFIXE_INCERTAIN for c in comptes):
        return ResultatComparaison(
            brut, 'incertain', [],
            "Résultat partagé entre les comptes %s, dont un compte courant d'associé (455) : règle à poser au référentiel. "
            "Le logiciel ne conclut pas ; la question est à trancher avec le cabinet." % ', '.join(comptes))
    inhabituel = _sens_inhabituel(affectations)
    message = ("Égal au centime : le résultat de l'exercice précédent (%s de %s) est partagé entre les comptes %s."
               % ('perte' if resultat > 0 else 'bénéfice', euros(abs(resultat)), ', '.join(comptes)))
    if inhabituel:
        message += ' ' + SENS_INHABITUEL
    return ResultatComparaison(brut, 'egal', [], message, sens_inhabituel=inhabituel, partage=True, comptes_partage=comptes)

def verdict_automatique(ouverture_n, cloture_n_1, personne_physique=False):
    """Documentation retirée de la version publique."""
    premier = comparer_ouverture_cloture(ouverture_n, cloture_n_1, None, personne_physique)
    if premier.verdict == 'egal' or not premier.ecarts_bruts:
        return premier
    resultat = resultat_exercice(cloture_n_1)
    ouv, clo = _soldes_par_cle(ouverture_n, personne_physique), _soldes_par_cle(cloture_n_1, personne_physique)
    brut = premier.ecarts_bruts
    if resultat == 0:
        apres = _verdict_apres_affectation(brut, ouv, clo, [])
        if apres.verdict == 'egal':
            return ResultatComparaison(brut, 'egal', [], "Égal au centime : le résultat de l'exercice précédent est nul.")
        return ResultatComparaison(brut, 'ecart', apres.ecarts_verdict, "Écart : %s. Le résultat de l'exercice précédent est nul."
                                   % _decrire_ecarts(apres.ecarts_verdict))
    candidats = _candidats(ouverture_n, cloture_n_1, personne_physique)
    destinations = _destinations_qui_conviennent(brut, ouv, clo, candidats, resultat)
    if destinations:
        return conclure_destinations(brut, destinations)
    nature = 'perte' if resultat > 0 else 'benefice'
    if not personne_physique:
        for compte in _candidats(ouverture_n, cloture_n_1, False, (PREFIXE_INCERTAIN,)):
            if _verdict_apres_affectation(brut, ouv, clo, [Affectation(compte, abs(resultat), nature)]).verdict == 'egal':
                return comparer_ouverture_cloture(ouverture_n, cloture_n_1, Affectation(compte, abs(resultat), nature))
        partage = _partage_du_resultat(brut, ouv, clo, resultat)
        if partage is not None:
            return partage
    return conclure_destinations(brut, [], _hypothese_la_plus_proche(brut, ouv, clo, candidats, resultat, personne_physique))

def solde_a_une_date(solde_prouve, date_prouvee, operations, date_cible):
    """Documentation retirée de la version publique."""
    if date_cible == date_prouvee:
        return solde_prouve
    if date_cible > date_prouvee:
        return solde_prouve + sum(m for (d, m) in operations if date_prouvee < d <= date_cible)
    return solde_prouve - sum(m for (d, m) in operations if date_cible < d <= date_prouvee)

def comparer_banque_releve(balance, soldes):
    """Documentation retirée de la version publique."""
    cumul = {}
    for l in balance:
        if l.compte.startswith('512'):
            cumul[l.compte] = cumul.get(l.compte, 0) + l.solde
    resultat = []
    for compte in sorted(cumul):
        solde_balance = cumul[compte]
        if compte not in soldes or soldes[compte] is None:
            resultat.append(ResultatBanque(compte, solde_balance, None, 'non_saisi', 0, 'relevé non saisi'))
            continue
        ecart = solde_balance - soldes[compte]
        if ecart == 0:
            resultat.append(ResultatBanque(compte, solde_balance, soldes[compte], 'egal', 0, 'égal au relevé'))
        else:
            resultat.append(ResultatBanque(compte, solde_balance, soldes[compte], 'ecart', ecart,
                                           'écart de %s' % euros(abs(ecart))))
    for compte in sorted(soldes):
        if compte not in cumul and soldes[compte] is not None and compte.startswith('512'):
            resultat.append(ResultatBanque(compte, 0, soldes[compte], 'sans_compte', 0,
                                           'relevé saisi pour un compte absent de la balance'))
    return resultat
