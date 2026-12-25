"""Documentation retirée de la version publique."""
from dataclasses import replace
from types import MappingProxyType

from . import controle_liasse as CL
from . import d2065_balance as a65
from .liasse import declaration_2065 as d65
from .liasse.controle_releve import case_depuis_resultat
from .liasse.correspondance import CaseInventaire

FORMULAIRES_IS = tuple(d65.FORMULAIRES_ASSEMBLES)

CODES_TEXTE_IS = frozenset(d65.CASES_IDENTIFICATION)
_AUCUNE_PORTEE = MappingProxyType({})

def nombres_is():
    """Documentation retirée de la version publique."""
    sortie = {(d65.TABLEAU, case) for case in d65.CASES_NOMBRE}
    for formulaire, codes in d65.NOMBRES_2058.items():
        sortie |= {(formulaire, case) for case in codes}
    return frozenset(c for c in sortie if not (c[0] == d65.TABLEAU and c[1] in CODES_TEXTE_IS))

def inventaire_is(millesime, repertoire_tables=None):
    """Documentation retirée de la version publique."""
    tables = a65.charger_tables_is(repertoire_tables).get(millesime)
    nombres = nombres_is()
    sortie = {}
    for formulaire in FORMULAIRES_IS:
        table = None if tables is None else tables.get(formulaire)
        lignes = () if table is None else table.lignes
        sortie[formulaire] = tuple(
            CaseInventaire(l.case, l.colonne, 'nombre' if (formulaire, l.case) in nombres else 'montant', l.libelle)
            for l in lignes if not (formulaire == d65.TABLEAU and l.case in CODES_TEXTE_IS))
    return sortie

def _termes_is(tables, formulaire, case, colonne):
    """Documentation retirée de la version publique."""
    table = None if tables is None else tables.get(formulaire)
    return () if table is None else CL._termes_de_table({formulaire: table}, formulaire, formulaire, '', case, colonne)

def _cases_is(resultat, inventaire, tables=None):
    """Documentation retirée de la version publique."""
    genres = {(f, c.case, c.colonne): c.genre for f, cases in inventaire.items() for c in cases}
    cases = {}
    for (formulaire, code, colonne), case_liasse in resultat.cases.items():
        if formulaire == d65.TABLEAU and code in CODES_TEXTE_IS:
            continue
        genre = genres.get((formulaire, code, colonne))
        if genre is None:
            raise CL.ErreurLiasse(f"case du calcul absente de l'inventaire : {formulaire} {code} (colonne {colonne})")
        rc = replace(case_liasse.resultat, degre=case_liasse.degre)
        if genre == 'nombre' and rc.valeur_centimes is not None:
            if rc.valeur_centimes % 100:
                raise CL.ErreurLiasse(f"nombre à centimes non nuls : {formulaire} {code} ({rc.valeur_centimes} centimes)")
            rc = replace(rc, valeur_centimes=None)
        rc = replace(rc, avertissements=tuple(rc.avertissements) + tuple(case_liasse.reserves))
        termes = _termes_is(tables, formulaire, code, colonne)
        for _signe, (_f, _p, terme, _c) in termes:
            if genres.get((formulaire, terme, colonne)) != genre:
                raise CL.ErreurLiasse(f"terme de genre différent de son total : {formulaire} {terme} (total {code}, colonne {colonne})")
        cc = case_depuis_resultat(formulaire, '', rc, termes, genre, colonne)
        cases[cc.cle] = cc
    return cases

def liasse_is(conn, id_societe, periode_debut, periode_fin, repertoire_tables=None):
    """Documentation retirée de la version publique."""
    fin = str(periode_fin)
    if not (fin[:4].isascii() and fin[:4].isdigit()):
        raise CL.ErreurLiasse(f"période illisible : {periode_debut!r} {periode_fin!r}")
    try:
        millesime = d65.millesime(fin)
    except d65.ErreurEntrees2065:
        raise CL.ErreurLiasse(f"période illisible : {periode_debut!r} {periode_fin!r}") from None
    inventaire = inventaire_is(millesime, repertoire_tables)
    calcul = a65.calculer_depuis_la_balance(conn, id_societe, int(fin[:4]), repertoire_tables)
    if isinstance(calcul, a65.Refus2065):
        return CL.LiasseCalculee(millesime, inventaire, {}, {}, motif=calcul.motif, issue=calcul.issue, noms_de_portee=_AUCUNE_PORTEE)
    exercice = (str(calcul.entrees.debut), str(calcul.entrees.fin))
    dates = dict(debut_releve=CL._fr(periode_debut), fin_releve=CL._fr(fin), debut_exercice=CL._fr(exercice[0]),
                 fin_exercice=CL._fr(exercice[1]))
    if fin != exercice[1] or CL._nombre_d_exercices_recoupant(conn, id_societe, periode_debut, fin) != 1:
        return CL.LiasseCalculee(millesime, inventaire, {}, {}, motif=CL.MOTIF_EXERCICE_LMNP.format(**dates), noms_de_portee=_AUCUNE_PORTEE,
                                 issue={**CL.ISSUE_EXERCICE_LMNP, 'params': {'id_societe': id_societe}})
    cases = _cases_is(calcul.resultat, inventaire, a65.charger_tables_is(repertoire_tables).get(millesime))
    notes = (CL.NOTE_PERIODE_LMNP.format(**dates),) if str(periode_debut) != exercice[0] else ()
    return CL.LiasseCalculee(calcul.resultat.millesime, inventaire, cases, {}, notes=notes, noms_de_portee=_AUCUNE_PORTEE)
