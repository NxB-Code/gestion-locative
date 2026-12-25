"""Documentation retirée de la version publique."""
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from db.declarations_deposees import ligne_sql
from db.faits_declares import periode_annuelle
from db.releves_liasse import cases_en_vigueur, releve_en_vigueur

from . import d2031_balance as a31
from . import d2033_balance as a33
from . import d2072_balance as a72
from .copro_n1 import reintegration_copro_existe
from .liasse import declaration_2031 as d31
from .liasse import declaration_2072 as d2
from .liasse.controle_releve import CaseRelevee, case_depuis_resultat, comparer_releve
from .liasse.correspondance import CaseInventaire, Correspondance, Rapprochement, charger_correspondance

NATURES_CONTROLEES = ('2072', '2031', '2065')
CASES_A2 = ('A', 'B', 'D', 'E', '22', '23', '24')
TERMES_E_A2 = ((1, 'A'), (-1, 'B'), (-1, 'D'))
FORMULAIRES_2072 = ('2072-A1', '2072-SD', '2072-A2')

NOMS_DE_PORTEE = MappingProxyType({'2072-A1': 'immeuble', '2072-A2': 'associé'})

NOTE_REVENU_NET = ("Le revenu net de l'immeuble ne se compare pas, faute de compléments de pièces au calcul : "
                   "ce n'est pas un écart.")
NOTE_REGULARISATION_IMMEUBLE_PRETE = ("Immeuble prêté : indiquez sur l'écran de la 2072 la régularisation de charges de copropriété de l'année précédente "
                                      "(0,00 € s'il n'y en a pas) pour que ces cases soient calculées.")
MOTIF_PERIODE = "La période n'est pas une année civile : la 2072 couvre l'année civile."

NOTE_COLONNE_NETTE_2065 = "La colonne « Net » de la 2050 n'a pas de code sur le formulaire : elle ne se saisit pas."

MOTIF_TABLES_ABSENTES = "Les tables du millésime {millesime} ne sont pas dans cette version du logiciel."

MOTIF_TABLES_ABSENTES_SANS_MILLESIME = "Les tables ne sont pas dans cette version du logiciel."
ISSUE_PERIODE = {'libelle': "Choisir une année civile", 'endpoint': 'fiscal.fiscal_synthese'}

FORMULAIRES_LMNP = ('2033-A', '2033-B', '2033-C', '2033-D', '2033-E', '2031')
_TABLES_2033 = (('2033-A', 'A'), ('2033-B', 'B'), ('2033-C', 'C'))
_TABLES_DEC3B = (('2033-D', 'D'), ('2033-E', 'E'), ('2031', '2031'))

CODES_TEXTE_2031 = ('A-DENOMINATION', 'A-ADRESSE', 'A-SIREN', 'EXO-DEBUT', 'EXO-FIN', 'REGIME', 'B-ACTIVITES')

CASES_A_COCHER_2031 = ('C6-44SEXIES', 'C6-ZRR', 'C6-ZFANG', 'C6-AUTRES', 'C6-ZFU', 'C6-ZRD', 'C6-JEI', 'C6-BUD', 'C6-ZDP', 'C6-FRR')

CASES_NOMBRE_LMNP = frozenset({('2033-D', '982-ter'), ('2033-E', '376'), ('2033-E', '657'), ('2033-E', '651'),
                               ('2033-E', '861'), ('2033-E', '023'), ('2033-E', 'E-DUREE')}
                              | {('2031', code) for code in CASES_A_COCHER_2031})

MOTIF_EXERCICE_LMNP = ("Contrôle impossible : la déclaration enregistrée porte sur la période du {debut_releve} au {fin_releve}, "
                       "le calcul sur l'exercice du {debut_exercice} au {fin_exercice}. Corrigez les dates de l'exercice si elles "
                       "sont fausses. La période d'une déclaration enregistrée ne se modifie pas encore dans le logiciel.")
MOTIF_EXERCICES_RECOUPENT = ("Contrôle impossible : plusieurs exercices recoupent la période de la déclaration enregistrée "
                             "(du {debut} au {fin}). Corrigez les dates des exercices pour qu'un seul couvre cette période.")
NOTE_PERIODE_LMNP = ("Exercice retenu par le calcul : du {debut_exercice} au {fin_exercice}. "
                     "La déclaration enregistrée indique du {debut_releve} au {fin_releve}.")
ISSUE_EXERCICE_LMNP = {'libelle': "Corriger les dates de l'exercice", 'endpoint': 'comptabilite.socle_comptes_exercices'}
NOTE_RUBRIQUES_2031 = ("Rubriques non monétaires de la 2031, non contrôlées : dénomination, adresse, SIREN, dates de l'exercice, "
                       "régime d'imposition, activité exercée (dates, textes et cases cochées ne se comparent pas à un montant).")

class ErreurLiasse(ValueError):
    """Documentation retirée de la version publique."""

@dataclass(frozen=True)
class LiasseCalculee:
    """Documentation retirée de la version publique."""
    millesime: int
    inventaire: dict
    cases: dict
    portees: dict
    motifs_de_portee: dict = field(default_factory=dict)
    motif: str = ''
    issue: object = None
    notes: tuple = ()
    noms_de_portee: object = NOMS_DE_PORTEE

@dataclass(frozen=True)
class Controle:
    """Documentation retirée de la version publique."""
    releve: object
    liasse: LiasseCalculee
    correspondance: object
    resultat: object
    tables_absentes: bool = False

def _nature(nature):
    if nature not in NATURES_CONTROLEES:
        raise ErreurLiasse(f"nature non contrôlée : {nature!r}")

def _inventaire_depuis_tables(tables):
    """Documentation retirée de la version publique."""
    if tables is None:
        a1 = tuple(CaseInventaire(c, 'N', 'montant', '') for c in d2.CODES_A1)
    else:
        vues = {}
        for nom in ('A1', 'A1-PRETE'):
            for ligne in tables[nom].lignes:
                vues.setdefault((ligne.case, ligne.colonne), CaseInventaire(ligne.case, ligne.colonne, 'montant', ligne.libelle))
        a1 = tuple(vues.values())
    return {'2072-A1': a1,
            '2072-SD': tuple(CaseInventaire(c, 'N', 'montant', '') for c in d2.CODES_SD),
            '2072-A2': tuple(CaseInventaire(c, 'N', 'montant', '') for c in CASES_A2)}

def inventaire_des_cases(nature, millesime, repertoire_tables=None):
    """Documentation retirée de la version publique."""
    _nature(nature)
    if nature == '2031':
        return _inventaire_lmnp(_tables_lmnp(repertoire_tables, millesime))
    if nature == '2065':
        from . import controle_liasse_is
        return controle_liasse_is.inventaire_is(millesime, repertoire_tables)
    return _inventaire_depuis_tables(a72.charger_tables(repertoire_tables, millesime))

def _tables_lmnp(repertoire_tables, millesime):
    """Documentation retirée de la version publique."""
    t33 = next(iter(a33.charger_tables_disponibles(repertoire_tables, millesime).values()), None)
    t3b = next(iter(a31.charger_tables_dec3b_disponibles(repertoire_tables, millesime).values()), None)
    sortie = {f: (None if t33 is None else t33[cle]) for f, cle in _TABLES_2033}
    sortie.update({f: (None if t3b is None else t3b[cle]) for f, cle in _TABLES_DEC3B})
    return sortie

def _inventaire_lmnp(tables):
    """Documentation retirée de la version publique."""
    sortie = {}
    for formulaire in FORMULAIRES_LMNP:
        table = tables[formulaire]
        lignes = () if table is None else table.lignes
        sortie[formulaire] = tuple(
            CaseInventaire(l.case, l.colonne, 'nombre' if (formulaire, l.case) in CASES_NOMBRE_LMNP else 'montant', l.libelle)
            for l in lignes if not (formulaire == '2031' and l.case in CODES_TEXTE_2031))
    return sortie

def _termes_de_table(tables, nom_table, formulaire, portee, case, colonne):
    """Documentation retirée de la version publique."""
    if tables is None or (case, colonne) not in tables[nom_table]:
        return ()
    ligne = tables[nom_table].ligne(case, colonne)
    if ligne.mode != 'formule':
        return ()
    return tuple((signe, (formulaire, portee, terme, colonne)) for signe, terme in ligne.termes)

def liasse_depuis_2072(resultat, tables_millesime):
    """Documentation retirée de la version publique."""
    genres = {(f, c.case, c.colonne): c.genre for f, cases in _inventaire_depuis_tables(tables_millesime).items() for c in cases}
    cases = {}

    def poser(formulaire, portee, rc, termes=(), colonne='N'):
        genre = genres.get((formulaire, rc.case, colonne))
        if genre is None:
            raise ErreurLiasse(f"case du calcul absente de l'inventaire : {formulaire} {rc.case} (colonne {colonne})")
        cc = case_depuis_resultat(formulaire, portee, rc, termes, genre, colonne, avertissements_incertains=True)
        cases[cc.cle] = cc

    for code, lignes in resultat.a1.items():
        loue = resultat.etats_immeubles[code] == d2.ETAT_IMMEUBLE_LOUE
        for rc in lignes.values():
            termes = _termes_de_table(tables_millesime, 'A1', '2072-A1', code, rc.case, rc.colonne) if loue else ()
            poser('2072-A1', code, rc, termes)
    ligne_a1_de = dict(d2.SD_DEPUIS_A1)
    for case, rc in resultat.sd.items():
        if case in ligne_a1_de:
            termes = tuple((1, ('2072-A1', code, ligne_a1_de[case], 'N')) for code in resultat.a1)
        else:
            termes = _termes_de_table(tables_millesime, 'SD', '2072-SD', '', case, rc.colonne)
        poser('2072-SD', '', rc, termes)
    for colonne in resultat.a2:
        portee = str(colonne.id)
        for case, rc in colonne.cases.items():
            termes = tuple((signe, ('2072-A2', portee, terme, 'N')) for signe, terme in TERMES_E_A2) if case == 'E' else ()
            poser('2072-A2', portee, rc, termes, colonne='N')
    portees = {'2072-A1': tuple((code, code) for code in resultat.a1),
               '2072-A2': tuple((str(c.id), c.initiales) for c in resultat.a2)}
    return cases, portees

def motifs_de_portee_2072(resultat):
    """Documentation retirée de la version publique."""
    sortie = {}
    for code, lignes in resultat.a1.items():
        if resultat.etats_immeubles[code] == d2.ETAT_IMMEUBLE_A_SERVIR:
            motif = next((rc.avertissements[0] for rc in lignes.values() if rc.avertissements), '')
            if motif:
                sortie[('2072-A1', code)] = motif
    return sortie

def notes_2072(resultat, regularisation_saisie=False):
    """Documentation retirée de la version publique."""
    notes = ()
    for code, lignes in resultat.a1.items():
        ligne_23 = lignes.get('23')
        if resultat.etats_immeubles[code] == d2.ETAT_IMMEUBLE_LOUE and ligne_23 is not None and ligne_23.etat == 'a_servir':
            notes += (NOTE_REVENU_NET,)
            break
    for code, lignes in resultat.a1.items():
        ligne_14 = lignes.get('14')
        if (not regularisation_saisie and resultat.etats_immeubles[code] == d2.ETAT_IMMEUBLE_PRETE
                and ligne_14 is not None and ligne_14.etat == 'a_servir'):
            notes += (NOTE_REGULARISATION_IMMEUBLE_PRETE,)
            break
    return notes

def _annee_civile(periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    debut, fin = str(periode_debut), str(periode_fin)
    if len(debut) == 10 and len(fin) == 10 and debut[:4] == fin[:4] and debut[4:] == '-01-01' and fin[4:] == '-12-31' \
            and debut[:4].isdigit():
        return int(debut[:4])
    return None

def _fr(iso):
    """Documentation retirée de la version publique."""
    iso = str(iso)
    if len(iso) == 10 and iso[4] == '-' and iso[7] == '-':
        return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"
    return iso

def _termes_lmnp(table, formulaire, case, colonne):
    """Documentation retirée de la version publique."""
    if table is None:
        return ()
    return _termes_de_table({formulaire: table}, formulaire, formulaire, '', case, colonne)

def _cases_lmnp(calcul, inventaire, tables):
    """Documentation retirée de la version publique."""
    genres = {(f, c.case, c.colonne): c.genre for f, cases in inventaire.items() for c in cases}
    colonnes = {}
    for (f, case, colonne) in genres:
        colonnes.setdefault((f, case), []).append(colonne)
    sources = (('2033-A', calcul.resultat2033.a), ('2033-B', calcul.resultat2033.b), ('2033-C', calcul.resultat2033.c),
               ('2033-D', calcul.resultat2033de.d), ('2033-E', calcul.resultat2033de.e), ('2031', calcul.resultat2031.cases))
    cases = {}
    for formulaire, lot in sources:
        for code, rc in lot.items():
            if formulaire == '2031' and code in CODES_TEXTE_2031:
                continue
            if isinstance(rc, d31.CaseTexte):
                raise ErreurLiasse(f"rubrique de texte hors de la liste des sept : {formulaire} {code}")
            possibles = colonnes.get((formulaire, code), [])
            if (formulaire, code, rc.colonne) in genres:
                colonne = rc.colonne
            elif len(possibles) == 1:
                colonne = possibles[0]
            else:
                raise ErreurLiasse(f"case du calcul absente de l'inventaire : {formulaire} {code} (colonne {rc.colonne})")
            genre = genres[(formulaire, code, colonne)]
            if genre == 'nombre' and rc.valeur_centimes is not None:
                if rc.valeur_centimes % 100:
                    raise ErreurLiasse(f"nombre à centimes non nuls : {formulaire} {code} ({rc.valeur_centimes} centimes)")
                rc = replace(rc, valeur_centimes=None)
            termes = _termes_lmnp(tables[formulaire], formulaire, code, colonne)
            cc = case_depuis_resultat(formulaire, '', rc, termes, genre, colonne)
            cases[cc.cle] = cc
    return cases

def _nombre_d_exercices_recoupant(conn, id_societe, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    ligne = ligne_sql(conn, "SELECT COUNT(*) AS n FROM exercices_comptables WHERE id_societe = ? AND COALESCE(archive, 0) = 0 "
                            "AND date_debut <= ? AND date_fin >= ?", (id_societe, str(periode_fin), str(periode_debut)))
    return ligne['n']

def _liasse_lmnp(conn, id_societe, periode_debut, periode_fin, repertoire_tables):
    """Documentation retirée de la version publique."""
    fin = str(periode_fin)
    if not (fin[:4].isascii() and fin[:4].isdigit()):
        raise ErreurLiasse(f"période illisible : {periode_debut!r} {periode_fin!r}")
    annee = int(fin[:4])
    millesime = annee + 1
    inventaire = inventaire_des_cases('2031', millesime, repertoire_tables)
    aucune = MappingProxyType({})
    calcul = a31.calculer_liasse_lmnp(id_societe, annee, repertoire_tables)
    if isinstance(calcul, a33.Refus2033):
        return LiasseCalculee(millesime, inventaire, {}, {}, motif=calcul.motif, issue=calcul.issue, noms_de_portee=aucune)
    exercice = (str(calcul.entrees.exercice_debut), str(calcul.entrees.exercice_fin))
    dates = dict(debut_releve=_fr(periode_debut), fin_releve=_fr(fin), debut_exercice=_fr(exercice[0]), fin_exercice=_fr(exercice[1]))
    plusieurs = fin == exercice[1] and _nombre_d_exercices_recoupant(conn, id_societe, periode_debut, fin) != 1
    if fin != exercice[1] or plusieurs:

        motif = (MOTIF_EXERCICES_RECOUPENT.format(debut=dates['debut_releve'], fin=dates['fin_releve']) if plusieurs
                 else MOTIF_EXERCICE_LMNP.format(**dates))
        return LiasseCalculee(millesime, inventaire, {}, {}, motif=motif, noms_de_portee=aucune,
                              issue={**ISSUE_EXERCICE_LMNP, 'params': {'id_societe': id_societe}})
    cases = _cases_lmnp(calcul, inventaire, _tables_lmnp(repertoire_tables, millesime))
    notes = (NOTE_RUBRIQUES_2031,)
    if str(periode_debut) != exercice[0]:
        notes = (NOTE_PERIODE_LMNP.format(**dates),) + notes
    return LiasseCalculee(millesime, inventaire, cases, {}, notes=notes, noms_de_portee=aucune)

def liasse_calculee(conn, id_societe, nature, periode_debut, periode_fin, repertoire_tables=None):
    """Documentation retirée de la version publique."""
    _nature(nature)
    if nature == '2031':
        return _liasse_lmnp(conn, id_societe, periode_debut, periode_fin, repertoire_tables)
    if nature == '2065':
        from . import controle_liasse_is
        return controle_liasse_is.liasse_is(conn, id_societe, periode_debut, periode_fin, repertoire_tables)
    annee = _annee_civile(periode_debut, periode_fin)
    if annee is None:
        annee = int(str(periode_fin)[:4]) if str(periode_fin)[:4].isdigit() else 0
        return LiasseCalculee(annee + 1, inventaire_des_cases(nature, annee + 1, repertoire_tables), {}, {},
                              motif=MOTIF_PERIODE, issue=ISSUE_PERIODE)
    millesime = annee + 1
    inventaire = inventaire_des_cases(nature, millesime, repertoire_tables)
    calcul = a72.calculer_depuis_la_balance(id_societe, annee, repertoire_tables)
    if isinstance(calcul, a72.Refus2072):
        return LiasseCalculee(millesime, inventaire, {}, {}, motif=calcul.motif, issue=calcul.issue)
    tables = a72.charger_tables(repertoire_tables, calcul.resultat.millesime)
    cases, portees = liasse_depuis_2072(calcul.resultat, tables)
    return LiasseCalculee(calcul.resultat.millesime, inventaire, cases, portees, motifs_de_portee_2072(calcul.resultat),
                          notes=notes_2072(calcul.resultat, reintegration_copro_existe(id_societe, annee)))

def controle_depuis(liasse, cases_relevees, correspondance):
    """Documentation retirée de la version publique."""
    portees = {formulaire: tuple(code for code, _ in lot) for formulaire, lot in liasse.portees.items()}
    return comparer_releve(cases_relevees, liasse.cases, correspondance, portees_calculees=portees,
                           motifs_de_portee=liasse.motifs_de_portee, motif_sans_calcul=liasse.motif,
                           noms_de_portee=liasse.noms_de_portee)

def motif_tables_absentes(millesime, periode_debut, periode_fin):
    """Documentation retirée de la version publique."""
    if _annee_civile(periode_debut, periode_fin) is None:
        return MOTIF_TABLES_ABSENTES_SANS_MILLESIME
    return MOTIF_TABLES_ABSENTES.format(millesime=millesime)

def _tables_absentes(nature, liasse, repertoire_tables):
    """Documentation retirée de la version publique."""
    if nature == '2072':
        return a72.charger_tables(repertoire_tables, liasse.millesime) is None
    if nature == '2031':
        return (a33.charger_tables(repertoire_tables, liasse.millesime) is None
                or a31.charger_tables_dec3b(repertoire_tables, liasse.millesime) is None)
    return not any(liasse.inventaire.values())

def controler(conn, id_societe, nature, periode_debut, periode_fin, repertoire_tables=None, repertoire_correspondances=None,
              variante='initiale'):
    """Documentation retirée de la version publique."""
    releve = releve_en_vigueur(conn, id_societe, nature, periode_debut, periode_fin, variante)
    liasse = liasse_calculee(conn, id_societe, nature, periode_debut, periode_fin, repertoire_tables)
    if releve is None:
        return Controle(None, liasse, None, None, _tables_absentes(nature, liasse, repertoire_tables))
    relevees = [CaseRelevee(c['formulaire'], c['portee'], c['code_recu'], c['colonne'], c['genre'], c['valeur'], c['libelle_lu'])
                for c in cases_en_vigueur(conn, releve['id'])]
    if _tables_absentes(nature, liasse, repertoire_tables):

        liasse = replace(liasse, cases={}, portees={}, motifs_de_portee={},
                         motif=liasse.motif or motif_tables_absentes(liasse.millesime, periode_debut, periode_fin))
        vers = {(r.formulaire, r.code_recu, r.colonne): Rapprochement(r.formulaire, r.code_recu, r.colonne, r.libelle_lu) for r in relevees}
        correspondance = Correspondance(nature, releve['presentation'], liasse.millesime, vers, {}, {}, {}, {})
        return Controle(releve, liasse, correspondance, controle_depuis(liasse, relevees, correspondance), True)
    else:
        correspondance = charger_correspondance(nature, releve['presentation'], liasse.millesime, liasse.inventaire,
                                                repertoire_correspondances)
    return Controle(releve, liasse, correspondance, controle_depuis(liasse, relevees, correspondance))

@dataclass(frozen=True)
class ControleEcran:
    """Documentation retirée de la version publique."""
    avec_releve: bool = False
    lignes: dict = field(default_factory=dict)
    sans_case: tuple = ()

def controle_pour_ecran(conn, id_societe, annee_de_cloture):
    """Documentation retirée de la version publique."""
    debut, fin = periode_annuelle(conn, id_societe, '2065', annee_de_cloture)
    if releve_en_vigueur(conn, id_societe, '2065', debut, fin, 'initiale') is None:
        return ControleEcran()
    controle = controler(conn, id_societe, '2065', debut, fin, variante='initiale')
    if controle.resultat is None:
        return ControleEcran()
    lignes, sans_case = {}, []
    for ligne in controle.resultat.lignes:
        if not ligne.case:
            sans_case.append(ligne)
            continue
        cle = (ligne.formulaire, ligne.case, ligne.colonne)
        if cle in lignes:
            raise ErreurLiasse(f"deux lignes du contrôle sur la même case : {cle[0]} {cle[1]} (colonne {cle[2]})")
        lignes[cle] = ligne
    return ControleEcran(True, lignes, tuple(sans_case))
