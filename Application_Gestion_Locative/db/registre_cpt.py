# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""

import logging
import re
import unicodedata
from typing import NamedTuple

MIGRATION_ID = '20261028_c1a_registre_partie_double'

STATUTS = ('brouillon', 'validee')
ORIGINES = ('manuel', 'deduit', 'a_nouveaux', 'contrepassation', 'extourne', 'cloture')
TYPES_TIERS = ('client', 'fournisseur', 'associe', 'autre')

COMPTES_TIERS_3 = ('401', '404', '411', '416', '455', '457')

JOURNAUX_DEFAUT = (
    ('BQ', 'Banque'),
    ('AC', 'Achats'),
    ('VT', 'Ventes et loyers'),
    ('OD', 'Opérations diverses'),
    ('AN', 'À-nouveaux'),
)

NIVEAUX = ('prouve', 'deduit', 'incertain')

COMPTES_SUPPRIMES_ANC_2022_06 = ('671', '771', '6788', '7788')
OUVERTURE_ANC_2022_06 = '2025-01-01'

_CONSEIL_ANC_2022_06 = {
    '67': ("Utilisez 678000 (charge exceptionnelle ou correction d'une erreur d'un exercice clos), 672000 en attente en "
           "cours d'exercice, 709600 pour une remise accordée, 654000 pour une créance irrécouvrable."),
    '77': ("Utilisez 778000 (produit exceptionnel ou correction d'une erreur d'un exercice clos), 772000 en attente en "
           "cours d'exercice, 709600 pour une remise accordée."),
}

_CORRECTION_ANC_2022_06 = {'67': 'au crédit du 778000', '77': 'au débit du 678000'}

ISSUE_ECRITURE_HERITEE = ("Cette écriture a été passée avant la mise à jour du plan de comptes : signalez-la au cabinet, "
                          "qui la reclassera.")

def _phrase_compte_supprime(compte):
    jour, mois, annee = OUVERTURE_ANC_2022_06[8:], OUVERTURE_ANC_2022_06[5:7], OUVERTURE_ANC_2022_06[:4]
    return f"Le compte {compte} n'existe plus pour un exercice ouvert depuis le {jour}/{mois}/{annee} (règlement ANC 2022-06)."

def message_compte_supprime(compte):
    """Documentation retirée de la version publique."""
    return _phrase_compte_supprime(compte) + " " + _CONSEIL_ANC_2022_06[compte[:2]]

def _date_fr(date_iso):
    return f"{date_iso[8:10]}/{date_iso[5:7]}/{date_iso[:4]}"

def message_contrepassation_compte_supprime(conn, compte, ecriture_origine):
    """Documentation retirée de la version publique."""
    phrase = _phrase_compte_supprime(compte)
    exercice = conn.execute("SELECT date_debut, date_fin, statut FROM exercices_comptables WHERE id_exercice = ?",
                            (ecriture_origine['id_exercice'],)).fetchone()
    if exercice is None or (exercice[2] != 'clos' and exercice[0] >= OUVERTURE_ANC_2022_06):
        return phrase + " " + ISSUE_ECRITURE_HERITEE
    if exercice[2] == 'ouvert':
        return (phrase + " Pour corriger cette écriture : contrepassez-la dans l'exercice d'origine, qui est encore ouvert, "
                f"à une date comprise entre le {_date_fr(ecriture_origine['date_ecriture'])} et le {_date_fr(exercice[1])}.")
    return (phrase + " Pour corriger cette écriture : l'exercice d'origine est clos ; passez une correction "
            f"{_CORRECTION_ANC_2022_06[compte[:2]]}, dans un exercice ouvert.")

def _sql_prefixe_supprime(expression, prefixe):
    return f"substr({expression}, 1, {len(prefixe)}) = '{prefixe}'"

def _sql_compte_supprime(expression):
    """Documentation retirée de la version publique."""
    return '(' + ' OR '.join(_sql_prefixe_supprime(expression, p) for p in COMPTES_SUPPRIMES_ANC_2022_06) + ')'

def _sql_exercice_ouvert_depuis_anc(expression_id_exercice):
    """Documentation retirée de la version publique."""
    return ("EXISTS (SELECT 1 FROM exercices_comptables x WHERE x.id_exercice = "
            f"{expression_id_exercice} AND x.date_debut >= '{OUVERTURE_ANC_2022_06}')")

def compte_supprime_pour_exercice(conn, id_exercice, compte):
    """Documentation retirée de la version publique."""
    return conn.execute(f"SELECT {_sql_compte_supprime(':compte')} AND {_sql_exercice_ouvert_depuis_anc(':exercice')}",
                        {'compte': str(compte), 'exercice': id_exercice}).fetchone()[0] == 1

def comptes_supprimes_herites(conn, id_societe):
    """Documentation retirée de la version publique."""
    return [tuple(ligne) for ligne in conn.execute(
        "SELECT DISTINCT l.compte, e.id_ecriture, e.numero FROM cpt_lignes l "
        "JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
        f"WHERE e.id_societe = ? AND e.statut = 'validee' AND {_sql_compte_supprime('l.compte')} "
        f"AND {_sql_exercice_ouvert_depuis_anc('e.id_exercice')} ORDER BY e.id_ecriture, l.compte", (id_societe,))]

def _controles_comptes_supprimes_ligne(ref_ecriture):
    """Documentation retirée de la version publique."""
    exercice = f"(SELECT e.id_exercice FROM cpt_ecritures e WHERE e.id_ecriture = {ref_ecriture})"
    return [(message_compte_supprime(f"{p}…"),
             f"{_sql_prefixe_supprime('NEW.compte', p)} AND {_sql_exercice_ouvert_depuis_anc(exercice)}")
            for p in COMPTES_SUPPRIMES_ANC_2022_06]

def _controles_comptes_supprimes_ecriture():
    """Documentation retirée de la version publique."""
    return [(message_compte_supprime(f"{p}…"),
             "EXISTS (SELECT 1 FROM cpt_lignes l WHERE l.id_ecriture = NEW.id_ecriture AND "
             f"{_sql_prefixe_supprime('l.compte', p)}) AND {_sql_exercice_ouvert_depuis_anc('NEW.id_exercice')}")
            for p in COMPTES_SUPPRIMES_ANC_2022_06]

class Compte(NamedTuple):
    """Documentation retirée de la version publique."""
    numero: str
    libelle: str
    pcg: str
    niveau: str = 'deduit'
    question: str = ''
    rattachements: tuple = ()

_QUESTIONS = {
    'Q2': ("Nature de ce compte à confirmer par le cabinet "
           "(et régime de TVA)."),
    'Q3': ("Traitement de la TVA de ce compte : "
           "à confirmer par le cabinet."),
    'Q4': ("Confirmer l'affectation de ce compte courant d'associé (créance sur "
           "l'associé)."),
}
_NIVEAUX_LETTRES = {'P': 'prouve', 'D': 'deduit', 'I': 'incertain'}

def _lire_plan_propre(texte):
    """Documentation retirée de la version publique."""
    comptes = []
    for ligne in texte.strip().splitlines():
        champs = [c.strip() for c in ligne.split(' | ')]
        if len(champs) != 5:
            raise ValueError(f"Ligne de plan illisible : {ligne!r}")
        numero, libelle, pcg, code_niveau, rattache = champs
        trouve = re.fullmatch(r'([PDI])(?: \((Q\d)\))?', code_niveau)
        if trouve is None:
            raise ValueError(f"Niveau illisible : {ligne!r}")
        niveau, question = _NIVEAUX_LETTRES[trouve.group(1)], _QUESTIONS.get(trouve.group(2), '')
        if rattache == '—':
            rattachements = ()
        elif rattache.startswith('associé '):
            rattachements = (('associe', rattache[len('associé '):].strip()),)
        else:
            rattachements = tuple(('bien', b.strip()) for b in rattache.split(','))
        comptes.append(Compte(numero, libelle, pcg, niveau, question, rattachements))
    return tuple(comptes)

def _lire_plan_generique(texte):
    """Documentation retirée de la version publique."""
    comptes = []
    for element in texte.replace('\n', ' · ').split(' · '):
        mots = element.split()
        if mots:
            comptes.append(Compte(mots[0], ' '.join(mots[1:-1]), mots[-1], 'deduit', '', ()))
    return tuple(comptes)

_QUESTION_1688 = ("Intérêts courus sur emprunts (compte 1688) : règle à trancher par le cabinet. "
                  "Compte inerte : aucune écriture automatique.")
_QUESTION_471 = ("Compte d'attente 471 pour une opération sans pièce : règle à trancher par le cabinet. "
                 "Compte inerte : aucune écriture automatique.")
COMPTES_PLAN_ANC_2022_06 = (
    Compte('672000', "Charges sur exercices antérieurs (compte d'attente, à solder à la clôture)", '672', 'prouve'),
    Compte('772000', "Produits sur exercices antérieurs (compte d'attente, à solder à la clôture)", '772', 'prouve'),
    Compte('678000', "Autres charges exceptionnelles (dont corrections d'erreurs)", '678', 'prouve'),
    Compte('778000', "Autres produits exceptionnels (dont corrections d'erreurs)", '778', 'prouve'),
    Compte('709600', 'Rabais, remises et ristournes accordés sur prestations de services', '7096', 'deduit'),
    Compte('654000', 'Pertes sur créances irrécouvrables', '654', 'prouve'),
    Compte('168800', 'Intérêts courus sur emprunts', '1688', 'deduit', _QUESTION_1688),
    Compte('471000', "Compte d'attente (opérations à justifier)", '471', 'deduit', _QUESTION_471),
)

PLANS_PAR_ENTITE = {}
PROFIL_PAR_ENTITE = {}

_PLAN_GENERIQUE_IS = _lire_plan_generique("""
101300 Capital souscrit appelé versé 1013 · 110000 Report à nouveau créditeur 110 · 119000 Report à nouveau débiteur 119
120000 Résultat de l'exercice (bénéfice) 120 · 129000 Résultat de l'exercice (perte) 129
164000 Emprunts auprès des établissements de crédit 164 · 165000 Dépôts et cautionnements reçus 165
211000 Terrains 211 · 213100 Bâtiments 2131 · 213500 Agencements de la construction 2135
218100 Agencements divers 2181 · 218400 Mobilier 2184 · 281310 Amortissements des bâtiments 28131
281350 Amortissements des agencements de la construction 28135 · 281810 Amortissements des agencements divers 28181
281840 Amortissements du mobilier 28184 · 401000 Fournisseurs 401 · 411000 Clients 411
444000 État, impôt sur les bénéfices 444 · 445510 TVA à décaisser 44551
445660 TVA déductible sur autres biens et services 44566 · 445670 Crédit de TVA à reporter 44567
445711 TVA collectée 10 % 44571 · 448600 État, charges à payer 4486 · 455000 Associés, comptes courants 4551
467000 Autres comptes débiteurs ou créditeurs 467 · 468600 Divers, charges à payer 4686
468700 Divers, produits à recevoir 4687 · 486000 Charges constatées d'avance 486 · 512000 Banque 512
606300 Fournitures d'entretien et de petit équipement 6063 · 614000 Charges de copropriété 614
615200 Entretien et réparations sur biens immobiliers 6152 · 616000 Primes d'assurance 616
622610 Honoraires comptables 6226 · 622700 Frais d'actes et de contentieux 6227 · 622800 Honoraires divers 6228
626100 Frais postaux 626 · 627000 Services bancaires et assimilés 627 · 635120 Taxes foncières 63512
635800 Autres droits 6358 · 658000 Pénalités et autres charges 658 · 661100 Intérêts des emprunts 6611
681120 Dotations aux amortissements des immobilisations corporelles 68112
695100 Impôts sur les bénéfices dus en France 6951 · 706100 Loyers 706 · 708100 Charges refacturées 708
758000 Produits divers de gestion courante 758
""") + COMPTES_PLAN_ANC_2022_06
_PLAN_GENERIQUE_EXPLOITANT_AJOUTS = _lire_plan_generique("""
108000 Compte de l'exploitant 108 · 408100 Fournisseurs, factures non parvenues 408
418100 Clients, produits non encore facturés 4181 · 445710 TVA collectée 44571
445860 TVA sur factures non parvenues 44586 · 445870 TVA sur factures à établir 44587
628100 Cotisations CGA 6281 · 706000 Prestations de services 706
""")

def _sans(plan, numeros):
    return tuple(c for c in plan if c.numero not in numeros)

PLANS_PAR_PROFIL = {
    'societe_is': _PLAN_GENERIQUE_IS,
    'exploitant': _sans(_PLAN_GENERIQUE_IS, ('101300', '110000', '119000', '444000', '695100', '455000', '445711'))
    + _PLAN_GENERIQUE_EXPLOITANT_AJOUTS,
    'sci_ir': _sans(_PLAN_GENERIQUE_IS, ('444000', '695100', '445510', '445660', '445670', '445711', '448600',
                                         '468600', '468700', '486000')),
}

def profil_pour(regime, forme_juridique=''):
    """Documentation retirée de la version publique."""
    regime = (regime or '').strip().upper()
    if regime == 'IS':
        return 'societe_is'
    if regime in ('LMNP', 'LMP'):
        return 'exploitant'
    if regime == 'IR' and _est_sci(forme_juridique):
        return 'sci_ir'
    return None

def _est_sci(forme_juridique):
    """Documentation retirée de la version publique."""
    texte = unicodedata.normalize('NFD', (forme_juridique or '').replace('.', ''))
    texte = ''.join(c for c in texte if not unicodedata.combining(c)).upper().strip()
    jetons = [j for j in re.split(r'[^A-Z0-9]+', texte) if j]
    return bool(jetons) and (jetons[0] == 'SCI' or jetons[:2] == ['SOCIETE', 'CIVILE'])

def plan_pour_regime(regime, forme_juridique=''):
    """Documentation retirée de la version publique."""
    profil = profil_pour(regime, forme_juridique)
    return None if profil is None else PLANS_PAR_PROFIL[profil]

def plan_pour_entite(id_societe, regime, forme_juridique=''):
    """Documentation retirée de la version publique."""
    profil = profil_pour(regime, forme_juridique)
    if profil is None:
        return None
    if id_societe in PLANS_PAR_ENTITE:
        if PROFIL_PAR_ENTITE[id_societe] == profil:
            return PLANS_PAR_ENTITE[id_societe]
        logging.getLogger(__name__).warning(
            "Plan de comptes : l'entité %s a un plan propre pour le profil « %s » mais son régime donne le profil « %s » : "
            "plan générique appliqué.", id_societe, PROFIL_PAR_ENTITE[id_societe], profil)
    return PLANS_PAR_PROFIL[profil]

_ISO_DATE_GLOB = "'[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'"

def _iso(colonne):
    """Documentation retirée de la version publique."""
    return (f"COALESCE(length({colonne}) = 10 AND {colonne} GLOB {_ISO_DATE_GLOB} "
            f"AND date({colonne}) = {colonne}, 0)")

def _horodatage(colonne):
    """Documentation retirée de la version publique."""
    return f"COALESCE(strftime('%Y-%m-%dT%H:%M:%S', {colonne}) = {colonne}, 0)"

_BLANCS = "' ' || char(9) || char(10) || char(13)"

def _vide(colonne):
    """Documentation retirée de la version publique."""
    return f"length(trim(COALESCE({colonne}, ''), {_BLANCS})) = 0"

def _non_vide(colonne):
    return f"length(trim({colonne}, {_BLANCS})) > 0"

DDL_TABLES = (
    """CREATE TABLE IF NOT EXISTS cpt_entites (
    id_societe     TEXT PRIMARY KEY REFERENCES societes(id_societe) ON UPDATE CASCADE ON DELETE RESTRICT,
    partie_double  INTEGER NOT NULL CHECK(partie_double IN (0, 1))
)""",
    f"""CREATE TABLE IF NOT EXISTS cpt_plan (
    id_societe  TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE ON DELETE RESTRICT,
    compte      TEXT NOT NULL CHECK(typeof(compte) = 'text' AND length(compte) BETWEEN 3 AND 8
                                    AND compte NOT GLOB '*[^0-9]*' AND substr(compte, 1, 1) BETWEEN '1' AND '7'),
    libelle     TEXT NOT NULL CHECK({_non_vide('libelle')}),
    actif       INTEGER NOT NULL DEFAULT 1 CHECK(actif IN (0, 1)),
    origine     TEXT NOT NULL DEFAULT 'ajout' CHECK(origine IN ('pcg', 'ajout')),
    PRIMARY KEY (id_societe, compte)
)""",
    f"""CREATE TABLE IF NOT EXISTS cpt_journaux (
    id_societe  TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE ON DELETE RESTRICT,
    code        TEXT NOT NULL CHECK(length(code) BETWEEN 2 AND 6 AND code NOT GLOB '*[^A-Z0-9]*'),
    libelle     TEXT NOT NULL CHECK({_non_vide('libelle')}),
    PRIMARY KEY (id_societe, code)
)""",
    f"""CREATE TABLE IF NOT EXISTS cpt_tiers (
    id_societe    TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE ON DELETE RESTRICT,
    code          TEXT NOT NULL CHECK({_non_vide('code')}),
    libelle       TEXT NOT NULL CHECK({_non_vide('libelle')}),
    type          TEXT NOT NULL CHECK(type IN ('client', 'fournisseur', 'associe', 'autre')),
    id_locataire  TEXT,
    PRIMARY KEY (id_societe, code)
)""",
    f"""CREATE TABLE IF NOT EXISTS cpt_ecritures (
    id_ecriture         INTEGER PRIMARY KEY,
    id_societe          TEXT NOT NULL REFERENCES cpt_entites(id_societe) ON UPDATE RESTRICT ON DELETE RESTRICT,
    id_exercice         TEXT NOT NULL REFERENCES exercices_comptables(id_exercice) ON UPDATE RESTRICT ON DELETE RESTRICT,
    journal             TEXT NOT NULL,
    date_ecriture       TEXT NOT NULL,
    piece_ref           TEXT NOT NULL DEFAULT '',
    piece_date          TEXT NOT NULL DEFAULT '',
    libelle             TEXT NOT NULL CHECK({_non_vide('libelle')}),
    statut              TEXT NOT NULL DEFAULT 'brouillon' CHECK(statut IN ('brouillon', 'validee')),
    numero              INTEGER CHECK(numero IS NULL OR (typeof(numero) = 'integer' AND numero >= 1)),
    date_validation     TEXT,
    contrepassation_de  INTEGER UNIQUE REFERENCES cpt_ecritures(id_ecriture) ON UPDATE RESTRICT ON DELETE RESTRICT,
    origine             TEXT NOT NULL DEFAULT 'manuel'
                        CHECK(origine IN ('manuel', 'deduit', 'a_nouveaux', 'contrepassation', 'extourne', 'cloture')),
    id_document         TEXT,
    empreinte           TEXT,
    cree_le             TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (id_societe, journal) REFERENCES cpt_journaux(id_societe, code) ON UPDATE RESTRICT ON DELETE RESTRICT,
    UNIQUE (id_societe, id_exercice, numero),
    CHECK((statut = 'brouillon' AND numero IS NULL AND date_validation IS NULL)
          OR (statut = 'validee' AND numero IS NOT NULL AND date_validation IS NOT NULL
              AND COALESCE(typeof(empreinte) = 'text' AND length(empreinte) = 64 AND empreinte NOT GLOB '*[^0-9a-f]*', 0))),
    CHECK((origine = 'contrepassation') = (contrepassation_de IS NOT NULL))
)""",
    f"""CREATE TABLE IF NOT EXISTS cpt_lignes (
    id_ligne       INTEGER PRIMARY KEY,
    id_ecriture    INTEGER NOT NULL REFERENCES cpt_ecritures(id_ecriture) ON UPDATE RESTRICT ON DELETE RESTRICT,
    rang           INTEGER NOT NULL CHECK(typeof(rang) = 'integer' AND rang >= 1),
    compte         TEXT NOT NULL,
    compaux_num    TEXT,
    compaux_lib    TEXT,
    libelle        TEXT NOT NULL DEFAULT '',
    debit          INTEGER NOT NULL DEFAULT 0 CHECK(typeof(debit) = 'integer' AND debit >= 0),
    credit         INTEGER NOT NULL DEFAULT 0 CHECK(typeof(credit) = 'integer' AND credit >= 0),
    lettrage       TEXT CHECK(lettrage IS NULL OR {_non_vide('lettrage')}),
    date_lettrage  TEXT,
    UNIQUE (id_ecriture, rang),
    CHECK((debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)),
    CHECK((lettrage IS NULL) = (date_lettrage IS NULL))
)""",
    """CREATE TABLE IF NOT EXISTS cpt_clotures (
    id_exercice    TEXT PRIMARY KEY REFERENCES exercices_comptables(id_exercice) ON UPDATE RESTRICT ON DELETE RESTRICT,
    date_cloture   TEXT NOT NULL,
    total_debit    INTEGER NOT NULL CHECK(typeof(total_debit) = 'integer'),
    total_credit   INTEGER NOT NULL CHECK(typeof(total_credit) = 'integer'),
    nb_ecritures   INTEGER NOT NULL CHECK(typeof(nb_ecritures) = 'integer'),
    empreinte      TEXT
)""",

    f"""CREATE TABLE IF NOT EXISTS cpt_passage_pcg (
    id_societe  TEXT NOT NULL,
    compte      TEXT NOT NULL,
    compte_pcg  TEXT NOT NULL CHECK(typeof(compte_pcg) = 'text' AND length(compte_pcg) BETWEEN 3 AND 8
                                    AND compte_pcg NOT GLOB '*[^0-9]*' AND substr(compte_pcg, 1, 1) BETWEEN '1' AND '7'
                                    AND substr(compte_pcg, 1, 3) = substr(compte, 1, 3)),
    niveau      TEXT NOT NULL CHECK(niveau IN ('prouve', 'deduit', 'incertain')),
    question    TEXT NOT NULL DEFAULT '' CHECK(typeof(question) = 'text'),
    PRIMARY KEY (id_societe, compte),
    CHECK(niveau <> 'incertain' OR {_non_vide('question')}),
    FOREIGN KEY (id_societe, compte) REFERENCES cpt_plan(id_societe, compte) ON UPDATE CASCADE ON DELETE CASCADE
)""",

    """CREATE TABLE IF NOT EXISTS cpt_rattachements (
    id_rattachement  INTEGER PRIMARY KEY,
    id_societe       TEXT NOT NULL,
    compte           TEXT NOT NULL,
    id_bien          TEXT REFERENCES biens(id_bien) ON UPDATE CASCADE ON DELETE CASCADE,
    id_associe       TEXT REFERENCES associes(id_associe) ON UPDATE CASCADE ON DELETE CASCADE,
    CHECK((id_bien IS NULL) <> (id_associe IS NULL)),
    UNIQUE (id_societe, compte, id_bien),
    UNIQUE (id_societe, compte, id_associe),
    FOREIGN KEY (id_societe, compte) REFERENCES cpt_plan(id_societe, compte) ON UPDATE CASCADE ON DELETE CASCADE
)""",
    "CREATE INDEX IF NOT EXISTS idx_cpt_rattachements_bien ON cpt_rattachements(id_bien)",
    "CREATE INDEX IF NOT EXISTS idx_cpt_rattachements_associe ON cpt_rattachements(id_associe)",
    "CREATE INDEX IF NOT EXISTS idx_cpt_ecritures_exercice ON cpt_ecritures(id_societe, id_exercice, statut)",
    "CREATE INDEX IF NOT EXISTS idx_cpt_lignes_ecriture ON cpt_lignes(id_ecriture)",
    "CREATE INDEX IF NOT EXISTS idx_cpt_lignes_compte ON cpt_lignes(compte)",
)

DDL_JOURNAL_CLOTURES = (
    f"""CREATE TABLE IF NOT EXISTS cpt_journal_clotures (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    id_societe               TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE RESTRICT ON DELETE RESTRICT,
    id_exercice              TEXT NOT NULL REFERENCES exercices_comptables(id_exercice) ON UPDATE RESTRICT ON DELETE RESTRICT,
    geste                    TEXT NOT NULL CHECK (geste IN ('verrouillage', 'arrete', 'levee')),
    horodatage               TEXT NOT NULL CHECK ({_horodatage('horodatage')}),
    initiales                TEXT NOT NULL CHECK (typeof(initiales) = 'text' AND length(initiales) BETWEEN 1 AND 10
                                 AND initiales NOT GLOB '*[^A-Z.]*' AND initiales GLOB '[A-Z]*'),
    profil                   TEXT NOT NULL CHECK (profil IN ('societe_is', 'exploitant', 'sci_ir')),
    motif                    TEXT NOT NULL DEFAULT '' CHECK (typeof(motif) = 'text'),
    accuse_ecritures_cloture INTEGER NOT NULL CHECK (typeof(accuse_ecritures_cloture) = 'integer' AND accuse_ecritures_cloture IN (0, 1)),
    accuse_exercice_vide     INTEGER NOT NULL CHECK (typeof(accuse_exercice_vide) = 'integer' AND accuse_exercice_vide IN (0, 1)),
    date_arrete              TEXT CHECK (date_arrete IS NULL OR {_iso('date_arrete')}),
    date_cloture             TEXT NOT NULL,
    total_debit              INTEGER NOT NULL CHECK (typeof(total_debit) = 'integer'),
    total_credit             INTEGER NOT NULL CHECK (typeof(total_credit) = 'integer'),
    nb_ecritures             INTEGER NOT NULL CHECK (typeof(nb_ecritures) = 'integer' AND nb_ecritures >= 0),
    empreinte_registre       TEXT NOT NULL CHECK (length(empreinte_registre) = 64 AND empreinte_registre NOT GLOB '*[^0-9a-f]*'),
    sauvegarde_nom           TEXT CHECK (sauvegarde_nom IS NULL OR sauvegarde_nom GLOB 'gestion_backup_cloture_*.db'),
    sauvegarde_dossier       TEXT CHECK (sauvegarde_dossier IS NULL OR length(sauvegarde_dossier) > 0),
    sauvegarde_sha256        TEXT CHECK (sauvegarde_sha256 IS NULL OR (length(sauvegarde_sha256) = 64
                                 AND sauvegarde_sha256 NOT GLOB '*[^0-9a-f]*')),
    sauvegarde_octets        INTEGER CHECK (sauvegarde_octets IS NULL OR (typeof(sauvegarde_octets) = 'integer' AND sauvegarde_octets > 0)),
    sauvegarde_controle      TEXT CHECK (sauvegarde_controle IS NULL OR length(sauvegarde_controle) > 0),
    CHECK (id > 0),
    CHECK ((geste = 'arrete') = (date_arrete IS NOT NULL)),
    CHECK ((geste = 'arrete') = (sauvegarde_nom IS NULL) AND (sauvegarde_nom IS NULL) = (sauvegarde_dossier IS NULL)
           AND (sauvegarde_nom IS NULL) = (sauvegarde_sha256 IS NULL) AND (sauvegarde_nom IS NULL) = (sauvegarde_octets IS NULL)
           AND (sauvegarde_nom IS NULL) = (sauvegarde_controle IS NULL)),
    CHECK (geste <> 'verrouillage' OR accuse_ecritures_cloture = 1),
    CHECK (geste <> 'verrouillage' OR nb_ecritures > 0 OR accuse_exercice_vide = 1),
    CHECK (geste <> 'levee' OR {_non_vide('motif')})
)""",
    "CREATE INDEX IF NOT EXISTS idx_cpt_journal_clotures_exercice ON cpt_journal_clotures(id_exercice, id)",
    "CREATE INDEX IF NOT EXISTS idx_cpt_journal_clotures_societe ON cpt_journal_clotures(id_societe, horodatage)",
)

TABLES_REGISTRE = ('cpt_entites', 'cpt_plan', 'cpt_journaux', 'cpt_tiers', 'cpt_ecritures', 'cpt_lignes',
                   'cpt_clotures', 'cpt_passage_pcg', 'cpt_rattachements', 'cpt_journal_clotures')

def _q(texte):
    return texte.replace("'", "''")

def _declencheur(nom, evenement, table, quand, controles):
    """Documentation retirée de la version publique."""
    corps = '\n'.join(f"    SELECT RAISE(ABORT, '{_q(msg)}') WHERE {cond};" for msg, cond in controles)
    when = f"\nWHEN {quand}" if quand else ''
    return nom, f"CREATE TRIGGER IF NOT EXISTS {nom}\n{evenement} ON {table}{when}\nBEGIN\n{corps}\nEND"

def _statut_parent(ref_ecriture):
    return f"(SELECT statut FROM cpt_ecritures WHERE id_ecriture = {ref_ecriture})"

def _utilise_compte(ref, validee_seulement=False):
    filtre = "e.statut = 'validee' AND " if validee_seulement else ''
    return ("EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
            f"WHERE {filtre}e.id_societe = {ref}.id_societe AND l.compte = {ref}.compte)")

def _utilise_journal(ref, validee_seulement=False):
    filtre = "e.statut = 'validee' AND " if validee_seulement else ''
    return (f"EXISTS (SELECT 1 FROM cpt_ecritures e WHERE {filtre}e.id_societe = {ref}.id_societe "
            f"AND e.journal = {ref}.code)")

def _utilise_tiers(ref, validee_seulement=False):
    filtre = "e.statut = 'validee' AND " if validee_seulement else ''
    return ("EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
            f"WHERE {filtre}e.id_societe = {ref}.id_societe AND l.compaux_num = {ref}.code)")

_MSG_EX = "Exercice comptable : "

_CHAMPS_ENTETE_FIGES = ("NEW.id_exercice IS NOT OLD.id_exercice OR NEW.id_societe IS NOT OLD.id_societe "
                        "OR NEW.date_debut IS NOT OLD.date_debut OR NEW.date_fin IS NOT OLD.date_fin")

_CHAMPS_VALIDE_FIGES = _CHAMPS_ENTETE_FIGES + " OR NEW.archive IS NOT OLD.archive"

def _entite_a_registre(ref):
    return f"EXISTS (SELECT 1 FROM cpt_entites ce WHERE ce.id_societe = {ref}.id_societe AND ce.partie_double = 1)"

_COLONNES_LIGNE_FIGEES = ("NEW.id_ligne IS NOT OLD.id_ligne OR NEW.id_ecriture IS NOT OLD.id_ecriture "
                          "OR NEW.rang IS NOT OLD.rang OR NEW.compte IS NOT OLD.compte "
                          "OR NEW.compaux_num IS NOT OLD.compaux_num OR NEW.compaux_lib IS NOT OLD.compaux_lib "
                          "OR NEW.libelle IS NOT OLD.libelle OR NEW.debit IS NOT OLD.debit "
                          "OR NEW.credit IS NOT OLD.credit")

def _controles_coherence_ecriture():
    """Documentation retirée de la version publique."""
    return [
        ("Comptabilité en partie double non exigée pour ce régime",
         "NOT EXISTS (SELECT 1 FROM cpt_entites WHERE id_societe = NEW.id_societe AND partie_double = 1)"),
        ("Exercice inconnu ou rattaché à une autre entité",
         "NOT EXISTS (SELECT 1 FROM exercices_comptables x "
         "WHERE x.id_exercice = NEW.id_exercice AND x.id_societe = NEW.id_societe)"),
        ("Exercice clos : aucune écriture ne peut y être créée ni modifiée ; corrigez par contrepassation "
         "dans un exercice ouvert",
         "EXISTS (SELECT 1 FROM exercices_comptables x WHERE x.id_exercice = NEW.id_exercice AND x.statut = 'clos')"),
        ("Exercice archivé : aucune écriture ne peut y être créée ni modifiée",
         "EXISTS (SELECT 1 FROM exercices_comptables x WHERE x.id_exercice = NEW.id_exercice "
         "AND COALESCE(x.archive, 0) <> 0)"),
        ("La date de l'écriture doit être une date réelle AAAA-MM-JJ", f"{_iso('NEW.date_ecriture')} = 0"),
        ("La date de l'écriture est hors de l'exercice (bornes comprises)",
         "NOT EXISTS (SELECT 1 FROM exercices_comptables x WHERE x.id_exercice = NEW.id_exercice "
         "AND NEW.date_ecriture >= x.date_debut AND NEW.date_ecriture <= x.date_fin)"),
        ("La date de la pièce doit être vide ou une date réelle AAAA-MM-JJ",
         f"NEW.piece_date <> '' AND {_iso('NEW.piece_date')} = 0"),
        ("Journal inconnu pour cette entité",
         "NOT EXISTS (SELECT 1 FROM cpt_journaux j WHERE j.id_societe = NEW.id_societe AND j.code = NEW.journal)"),
        ("Contrepassation : l'écriture d'origine doit être validée, de la même entité, et ne pas être elle-même "
         "une contrepassation",
         "NEW.contrepassation_de IS NOT NULL AND NOT EXISTS (SELECT 1 FROM cpt_ecritures o "
         "WHERE o.id_ecriture = NEW.contrepassation_de AND o.statut = 'validee' "
         "AND o.id_societe = NEW.id_societe AND o.contrepassation_de IS NULL)"),
    ] + _controles_comptes_supprimes_ecriture()

def _controles_coherence_ligne(ref_ecriture):

    return _controles_comptes_supprimes_ligne(ref_ecriture) + [
        ("Compte absent du plan de cette entité ou inactif",
         "NOT EXISTS (SELECT 1 FROM cpt_plan p JOIN cpt_ecritures e ON e.id_societe = p.id_societe "
         f"WHERE e.id_ecriture = {ref_ecriture} AND p.compte = NEW.compte AND p.actif = 1)"),
        ("Le lettrage ne s'applique qu'à une écriture validée",
         "NEW.lettrage IS NOT NULL OR NEW.date_lettrage IS NOT NULL"),
    ]

def _declencheurs_ecritures():
    mess_fige = "Écriture validée : intangible ; corrigez par contrepassation"
    sur_validation = "OLD.statut = 'brouillon' AND NEW.statut = 'validee'"
    sommes = ("COALESCE((SELECT SUM(debit) FROM cpt_lignes WHERE id_ecriture = OLD.id_ecriture), 0)",
              "COALESCE((SELECT SUM(credit) FROM cpt_lignes WHERE id_ecriture = OLD.id_ecriture), 0)")
    prefixes = "substr(l.compte, 1, 3) IN (" + ", ".join(f"'{c}'" for c in COMPTES_TIERS_3) + ")"
    return [

        _declencheur('trg_cpt_ecr_insert_brouillon', 'BEFORE INSERT', 'cpt_ecritures', "NEW.statut <> 'brouillon'",
                     [("Une écriture se crée en brouillon ; elle ne passe en validée que par sa validation", "1")]),
        _declencheur('trg_cpt_ecr_coherence_insert', 'BEFORE INSERT', 'cpt_ecritures', None,
                     _controles_coherence_ecriture()),
        _declencheur('trg_cpt_ecr_coherence_update', 'BEFORE UPDATE', 'cpt_ecritures', "OLD.statut = 'brouillon'",
                     _controles_coherence_ecriture()),

        _declencheur('trg_cpt_ecr_collision_id', 'BEFORE INSERT', 'cpt_ecritures',
                     "NEW.id_ecriture IS NOT NULL AND EXISTS (SELECT 1 FROM cpt_ecritures o "
                     "WHERE o.id_ecriture = NEW.id_ecriture AND o.statut = 'validee')",
                     [(mess_fige + " (identifiant déjà pris par une écriture validée)", "1")]),
        _declencheur('trg_cpt_ecr_collision_numero', 'BEFORE INSERT', 'cpt_ecritures',
                     "NEW.numero IS NOT NULL AND EXISTS (SELECT 1 FROM cpt_ecritures o "
                     "WHERE o.id_societe = NEW.id_societe AND o.id_exercice = NEW.id_exercice "
                     "AND o.numero = NEW.numero AND o.statut = 'validee')",
                     [(mess_fige + " (numéro déjà pris par une écriture validée)", "1")]),
        _declencheur('trg_cpt_ecr_collision_contre_insert', 'BEFORE INSERT', 'cpt_ecritures',
                     "NEW.contrepassation_de IS NOT NULL AND EXISTS (SELECT 1 FROM cpt_ecritures o "
                     "WHERE o.contrepassation_de = NEW.contrepassation_de AND o.statut = 'validee')",
                     [("Cette écriture a déjà été contrepassée", "1")]),
        _declencheur('trg_cpt_ecr_collision_contre_update', 'BEFORE UPDATE OF contrepassation_de', 'cpt_ecritures',
                     "NEW.contrepassation_de IS NOT NULL AND EXISTS (SELECT 1 FROM cpt_ecritures o "
                     "WHERE o.contrepassation_de = NEW.contrepassation_de AND o.statut = 'validee' "
                     "AND o.id_ecriture IS NOT OLD.id_ecriture)",
                     [("Cette écriture a déjà été contrepassée", "1")]),
        _declencheur('trg_cpt_ecr_id_immuable', 'BEFORE UPDATE OF id_ecriture', 'cpt_ecritures',
                     "NEW.id_ecriture IS NOT OLD.id_ecriture",
                     [("L'identifiant d'une écriture ne change jamais", "1")]),

        _declencheur('trg_cpt_val_equilibre', 'BEFORE UPDATE', 'cpt_ecritures', sur_validation, [
            ("Écriture non validable : au moins deux lignes sont nécessaires",
             "(SELECT COUNT(*) FROM cpt_lignes WHERE id_ecriture = OLD.id_ecriture) < 2"),
            ("Écriture non validable : le total des débits diffère du total des crédits",
             f"{sommes[0]} <> {sommes[1]}"),
            ("Écriture non validable : total nul", f"{sommes[0]} = 0"),
        ]),
        _declencheur('trg_cpt_val_numero', 'BEFORE UPDATE', 'cpt_ecritures', sur_validation, [
            ("Numéro d'écriture non continu : il doit valoir le plus grand numéro validé de l'entité et de "
             "l'exercice, plus un",
             "NEW.numero IS NOT (COALESCE((SELECT MAX(numero) FROM cpt_ecritures WHERE statut = 'validee' "
             "AND id_societe = NEW.id_societe AND id_exercice = NEW.id_exercice), 0) + 1)"),
        ]),
        _declencheur('trg_cpt_val_chrono', 'BEFORE UPDATE', 'cpt_ecritures', sur_validation, [
            ("La date de validation doit être un horodatage réel AAAA-MM-JJTHH:MM:SS",
             f"{_horodatage('NEW.date_validation')} = 0"),
            ("La date de validation ne peut pas précéder celle d'une écriture déjà validée dans l'exercice",
             "NEW.date_validation < COALESCE((SELECT MAX(date_validation) FROM cpt_ecritures "
             "WHERE statut = 'validee' AND id_exercice = NEW.id_exercice), '')"),
            ("La date de validation ne peut pas être postérieure à demain (horloge du poste à vérifier)",
             "NEW.date_validation > strftime('%Y-%m-%dT%H:%M:%S', 'now', '+1 day')"),
        ]),
        _declencheur('trg_cpt_val_exercice', 'BEFORE UPDATE', 'cpt_ecritures', sur_validation, [
            ("Écriture non validable : l'exercice doit être « ouvert » et non archivé (un exercice « à vérifier » "
             "n'accepte que des brouillons)",
             "NOT EXISTS (SELECT 1 FROM exercices_comptables x WHERE x.id_exercice = NEW.id_exercice "
             "AND x.statut = 'ouvert' AND COALESCE(x.archive, 0) = 0)"),
        ]),
        _declencheur('trg_cpt_val_piece', 'BEFORE UPDATE', 'cpt_ecritures', sur_validation, [
            ("Écriture non validable : la référence de la pièce est obligatoire", _vide('NEW.piece_ref')),
            ("Écriture non validable : la date de la pièce est obligatoire", _vide('NEW.piece_date')),
        ]),
        _declencheur('trg_cpt_val_libelles', 'BEFORE UPDATE', 'cpt_ecritures', sur_validation, [
            ("Écriture non validable : chaque ligne doit avoir un libellé",
             f"EXISTS (SELECT 1 FROM cpt_lignes WHERE id_ecriture = OLD.id_ecriture AND {_vide('libelle')})"),
        ]),
        _declencheur('trg_cpt_val_contre', 'BEFORE UPDATE', 'cpt_ecritures',
                     f"{sur_validation} AND NEW.contrepassation_de IS NOT NULL", [
            ("Contrepassation non validable : l'écriture d'origine doit être validée, de la même entité, et ne pas "
             "être elle-même une contrepassation",
             "NOT EXISTS (SELECT 1 FROM cpt_ecritures o WHERE o.id_ecriture = NEW.contrepassation_de "
             "AND o.statut = 'validee' AND o.id_societe = NEW.id_societe AND o.contrepassation_de IS NULL)"),
            ("Contrepassation non validable : elle doit porter le même journal et la même pièce que l'origine, "
             "à une date égale ou postérieure",
             "EXISTS (SELECT 1 FROM cpt_ecritures o WHERE o.id_ecriture = NEW.contrepassation_de AND "
             "(o.journal IS NOT NEW.journal OR o.piece_ref IS NOT NEW.piece_ref "
             "OR NEW.date_ecriture < o.date_ecriture))"),
            ("Contrepassation non validable : elle doit avoir autant de lignes que l'origine",
             "(SELECT COUNT(*) FROM cpt_lignes WHERE id_ecriture = OLD.id_ecriture) "
             "<> (SELECT COUNT(*) FROM cpt_lignes WHERE id_ecriture = NEW.contrepassation_de)"),
            ("Contrepassation non validable : chaque ligne doit reprendre le compte et le tiers de la ligne de même "
             "rang de l'origine, débit et crédit inversés",
             "EXISTS (SELECT 1 FROM cpt_lignes l WHERE l.id_ecriture = OLD.id_ecriture AND NOT EXISTS "
             "(SELECT 1 FROM cpt_lignes o WHERE o.id_ecriture = NEW.contrepassation_de AND o.rang = l.rang "
             "AND o.compte = l.compte AND o.compaux_num IS l.compaux_num AND o.debit = l.credit "
             "AND o.credit = l.debit))"),
        ]),
        _declencheur('trg_cpt_val_comptes', 'BEFORE UPDATE', 'cpt_ecritures', sur_validation, [
            ("Écriture non validable : un compte de ligne est absent du plan de cette entité ou inactif",
             "EXISTS (SELECT 1 FROM cpt_lignes l WHERE l.id_ecriture = OLD.id_ecriture AND NOT EXISTS "
             "(SELECT 1 FROM cpt_plan p WHERE p.id_societe = NEW.id_societe AND p.compte = l.compte "
             "AND p.actif = 1))"),
        ]),
        _declencheur('trg_cpt_val_tiers', 'BEFORE UPDATE', 'cpt_ecritures', sur_validation, [
            ("Écriture non validable : un compte fournisseur, client ou associé exige un tiers connu de l'entité",
             "EXISTS (SELECT 1 FROM cpt_lignes l WHERE l.id_ecriture = OLD.id_ecriture AND (" + prefixes + ") "
             "AND (l.compaux_num IS NULL OR NOT EXISTS (SELECT 1 FROM cpt_tiers t "
             "WHERE t.id_societe = NEW.id_societe AND t.code = l.compaux_num)))"),
            ("Écriture non validable : un tiers de ligne est inconnu de l'entité",
             "EXISTS (SELECT 1 FROM cpt_lignes l WHERE l.id_ecriture = OLD.id_ecriture AND l.compaux_num IS NOT NULL "
             "AND NOT EXISTS (SELECT 1 FROM cpt_tiers t WHERE t.id_societe = NEW.id_societe "
             "AND t.code = l.compaux_num))"),
            ("Écriture non validable : le type du tiers ne correspond pas au compte (401 et 404 : fournisseur ; "
             "411 et 416 : client ; 455 et 457 : associé)",
             "EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_tiers t ON t.id_societe = NEW.id_societe "
             "AND t.code = l.compaux_num WHERE l.id_ecriture = OLD.id_ecriture AND t.type IS NOT CASE "
             "WHEN substr(l.compte, 1, 3) IN ('401', '404') THEN 'fournisseur' "
             "WHEN substr(l.compte, 1, 3) IN ('411', '416') THEN 'client' "
             "WHEN substr(l.compte, 1, 3) IN ('455', '457') THEN 'associe' "
             "ELSE t.type END)"),
            ("Écriture non validable : le libellé du tiers recopié sur la ligne diffère de celui du tiers",
             "EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_tiers t ON t.id_societe = NEW.id_societe "
             "AND t.code = l.compaux_num WHERE l.id_ecriture = OLD.id_ecriture AND l.compaux_lib IS NOT t.libelle)"),
        ]),

        _declencheur('trg_cpt_ecr_validee_update', 'BEFORE UPDATE', 'cpt_ecritures', "OLD.statut = 'validee'",
                     [(mess_fige, "1")]),
        _declencheur('trg_cpt_ecr_validee_delete', 'BEFORE DELETE', 'cpt_ecritures', "OLD.statut = 'validee'",
                     [(mess_fige, "1")]),
    ]

def _declencheurs_lignes():
    mess = "Ligne d'une écriture validée : intangible (seul le lettrage se modifie) ; corrigez par contrepassation"
    parent_nouveau = _statut_parent('NEW.id_ecriture')
    parent_ancien = _statut_parent('OLD.id_ecriture')
    return [
        _declencheur('trg_cpt_lig_insert', 'BEFORE INSERT', 'cpt_lignes', None,
                     [("Ligne refusée : l'écriture est introuvable ou validée (ses lignes sont intangibles)",
                       f"{parent_nouveau} IS NOT 'brouillon'")] + _controles_coherence_ligne('NEW.id_ecriture')),
        _declencheur('trg_cpt_lig_update_brouillon', 'BEFORE UPDATE', 'cpt_lignes',
                     f"{parent_nouveau} IS 'brouillon'", _controles_coherence_ligne('NEW.id_ecriture')),
        _declencheur('trg_cpt_lig_update_fige', 'BEFORE UPDATE', 'cpt_lignes',
                     f"({parent_ancien} IS NOT 'brouillon' OR {parent_nouveau} IS NOT 'brouillon') "
                     f"AND ({_COLONNES_LIGNE_FIGEES})", [(mess, "1")]),
        _declencheur('trg_cpt_lig_lettrage', 'BEFORE UPDATE OF lettrage, date_lettrage', 'cpt_lignes',
                     f"{parent_nouveau} IS 'validee'", [
                         ("Lettrage : la date doit être une date réelle AAAA-MM-JJ",
                          f"NEW.date_lettrage IS NOT NULL AND {_iso('NEW.date_lettrage')} = 0"),
                         ("Lettrage : la date ne peut pas précéder celle de l'écriture",
                          "NEW.date_lettrage IS NOT NULL AND NEW.date_lettrage < "
                          "(SELECT date_ecriture FROM cpt_ecritures WHERE id_ecriture = NEW.id_ecriture)"),
                     ]),
        _declencheur('trg_cpt_lig_delete', 'BEFORE DELETE', 'cpt_lignes', f"{parent_ancien} IS 'validee'",
                     [(mess, "1")]),
        _declencheur('trg_cpt_lig_collision_id', 'BEFORE INSERT', 'cpt_lignes',
                     "NEW.id_ligne IS NOT NULL AND EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_ecritures e "
                     "ON e.id_ecriture = l.id_ecriture WHERE l.id_ligne = NEW.id_ligne AND e.statut = 'validee')",
                     [(mess + " (identifiant déjà pris par une ligne validée)", "1")]),
        _declencheur('trg_cpt_lig_collision_rang', 'BEFORE INSERT', 'cpt_lignes',
                     "EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
                     "WHERE l.id_ecriture = NEW.id_ecriture AND l.rang = NEW.rang AND e.statut = 'validee')",
                     [(mess + " (rang déjà pris par une ligne validée)", "1")]),
        _declencheur('trg_cpt_lig_id_immuable', 'BEFORE UPDATE OF id_ligne', 'cpt_lignes',
                     "NEW.id_ligne IS NOT OLD.id_ligne", [("L'identifiant d'une ligne ne change jamais", "1")]),
    ]

def _dernier_geste(ref_exercice):
    """Documentation retirée de la version publique."""
    return (f"(SELECT j.geste FROM cpt_journal_clotures j WHERE j.id_exercice = {ref_exercice} "
            "ORDER BY j.id DESC LIMIT 1)")

def _levee_en_cours(ref):
    """Documentation retirée de la version publique."""
    return (f"({_dernier_geste(ref + '.id_exercice')} IS 'levee' AND NOT EXISTS "
            f"(SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = {ref}.id_exercice))")

def _declencheurs_exercices():
    figes = _CHAMPS_ENTETE_FIGES
    passe_a_clos = "NEW.statut = 'clos' AND OLD.statut IS NOT 'clos'"

    return [
        _declencheur('trg_cpt_ex_clos_sans_cloture', 'BEFORE UPDATE OF statut', 'exercices_comptables',
                     f"{passe_a_clos} AND {_entite_a_registre('OLD')}",
                     [(_MSG_EX + "il ne passe à « clos » que par la procédure de clôture, qui enregistre d'abord "
                       "la clôture", "NOT EXISTS (SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = OLD.id_exercice)"),

                      (_MSG_EX + "il ne passe à « clos » que par « Verrouiller la saisie », qui trace le verrouillage",
                       "EXISTS (SELECT 1 FROM cpt_journal_clotures j WHERE j.id_exercice = OLD.id_exercice) AND "
                       f"{_dernier_geste('OLD.id_exercice')} IS NOT 'verrouillage'")]),
        _declencheur('trg_cpt_ex_clos_sans_cloture_ins', 'BEFORE INSERT', 'exercices_comptables',
                     f"NEW.statut = 'clos' AND {_entite_a_registre('NEW')}",
                     [(_MSG_EX + "il ne se crée pas « clos » ; la clôture passe par la procédure de clôture",
                       "NOT EXISTS (SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = NEW.id_exercice)")]),
        _declencheur('trg_cpt_ex_clos_irreversible', 'BEFORE UPDATE OF statut', 'exercices_comptables',
                     f"OLD.statut = 'clos' AND NEW.statut IS NOT 'clos' AND {_entite_a_registre('OLD')}",
                     [(_MSG_EX + "verrouillé, il ne se rouvre que par « Lever le verrou », avant l'arrêté des comptes et "
                       "tout dépôt ; sinon corrigez dans un exercice ouvert",
                       f"NOT (NEW.statut IS 'ouvert' AND {_levee_en_cours('OLD')})")]),

        _declencheur('trg_cpt_ex_clos_fige', 'BEFORE UPDATE OF id_exercice, id_societe, date_debut, date_fin, archive',
                     'exercices_comptables',

                     f"OLD.statut = 'clos' AND ({_entite_a_registre('OLD')} OR {_entite_a_registre('NEW')}) "
                     f"AND ({figes} OR NEW.archive IS NOT OLD.archive)",
                     [(_MSG_EX + "clos, ses dates et son entité sont figées, son archivage aussi", "1")]),
        _declencheur('trg_cpt_ex_valide_fige',
                     'BEFORE UPDATE OF id_exercice, id_societe, date_debut, date_fin, archive, statut',
                     'exercices_comptables',
                     "EXISTS (SELECT 1 FROM cpt_ecritures e WHERE e.id_exercice = OLD.id_exercice "
                     f"AND e.statut = 'validee') AND ({_CHAMPS_VALIDE_FIGES} "
                     "OR (NEW.statut IS NOT OLD.statut AND NEW.statut <> 'clos' AND NOT "
                     f"(OLD.statut = 'clos' AND NEW.statut = 'ouvert' AND {_levee_en_cours('OLD')})))",
                     [(_MSG_EX + "il porte des écritures validées, ses dates, son entité, son archivage et son statut "
                       "(hors clôture) sont figés", "1")]),
        _declencheur('trg_cpt_ex_clos_brouillon', 'BEFORE UPDATE OF statut', 'exercices_comptables', passe_a_clos,
                     [(_MSG_EX + "il reste des brouillons ; validez-les ou supprimez-les avant la clôture",
                       "EXISTS (SELECT 1 FROM cpt_ecritures e WHERE e.id_exercice = OLD.id_exercice "
                       "AND e.statut = 'brouillon')")]),

        _declencheur('trg_cpt_ex_delete', 'BEFORE DELETE', 'exercices_comptables',
                     "EXISTS (SELECT 1 FROM cpt_ecritures e WHERE e.id_exercice = OLD.id_exercice) "
                     "OR EXISTS (SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = OLD.id_exercice) "
                     "OR EXISTS (SELECT 1 FROM cpt_journal_clotures j WHERE j.id_exercice = OLD.id_exercice) "
                     f"OR (OLD.statut = 'clos' AND {_entite_a_registre('OLD')})",
                     [(_MSG_EX + "il porte des écritures, une clôture, une trace de la procédure de clôture ou est clos, "
                       "il ne se supprime pas", "1")]),
        _declencheur('trg_cpt_ex_replace', 'BEFORE INSERT', 'exercices_comptables',
                     "EXISTS (SELECT 1 FROM exercices_comptables x WHERE x.id_exercice = NEW.id_exercice) AND "
                     "(EXISTS (SELECT 1 FROM cpt_ecritures e WHERE e.id_exercice = NEW.id_exercice) "
                     "OR EXISTS (SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = NEW.id_exercice) "
                     "OR EXISTS (SELECT 1 FROM cpt_journal_clotures j WHERE j.id_exercice = NEW.id_exercice))",
                     [(_MSG_EX + "il porte des écritures, une clôture ou une trace de la procédure de clôture, il ne se "
                       "remplace pas", "1")]),
        _declencheur('trg_cpt_ex_replace_update', 'BEFORE UPDATE OF id_exercice', 'exercices_comptables',
                     "NEW.id_exercice IS NOT OLD.id_exercice AND "
                     "(EXISTS (SELECT 1 FROM cpt_ecritures e WHERE e.id_exercice = NEW.id_exercice) "
                     "OR EXISTS (SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = NEW.id_exercice) "
                     "OR EXISTS (SELECT 1 FROM cpt_journal_clotures j WHERE j.id_exercice = NEW.id_exercice) "
                     "OR EXISTS (SELECT 1 FROM cpt_journal_clotures j WHERE j.id_exercice = OLD.id_exercice))",
                     [(_MSG_EX + "l'identifiant visé, ou l'identifiant actuel, porte des écritures, une clôture ou une "
                       "trace de la procédure de clôture", "1")]),
    ]

def _declencheurs_referentiels():

    entite_utilisee = ("(EXISTS (SELECT 1 FROM cpt_ecritures e WHERE e.id_societe = {0}.id_societe) "
                       "OR EXISTS (SELECT 1 FROM cpt_clotures c JOIN exercices_comptables x "
                       "ON x.id_exercice = c.id_exercice WHERE x.id_societe = {0}.id_societe) "
                       "OR EXISTS (SELECT 1 FROM exercices_comptables x WHERE x.id_societe = {0}.id_societe "
                       "AND x.statut = 'clos'))")
    return [

        _declencheur('trg_cpt_ent_update', 'BEFORE UPDATE', 'cpt_entites',
                     f"{entite_utilisee.format('OLD')} OR (NEW.id_societe IS NOT OLD.id_societe AND "
                     f"{entite_utilisee.format('NEW')})",
                     [("Cette entité porte des écritures, une clôture ou un exercice clos : son registre en partie double ne change plus", "1")]),
        _declencheur('trg_cpt_ent_delete', 'BEFORE DELETE', 'cpt_entites', entite_utilisee.format('OLD'),
                     [("Cette entité porte des écritures, une clôture ou un exercice clos : son registre en partie double ne se supprime pas", "1")]),
        _declencheur('trg_cpt_ent_replace', 'BEFORE INSERT', 'cpt_entites',
                     "EXISTS (SELECT 1 FROM cpt_entites x WHERE x.id_societe = NEW.id_societe) AND "
                     + entite_utilisee.format('NEW'),
                     [("Cette entité porte des écritures, une clôture ou un exercice clos : son registre en partie double ne se remplace pas", "1")]),
        _declencheur('trg_cpt_plan_libelle', 'BEFORE UPDATE OF libelle', 'cpt_plan',
                     f"NEW.libelle IS NOT OLD.libelle AND {_utilise_compte('OLD', True)}",
                     [("Ce compte est utilisé par des écritures validées : son libellé ne change plus", "1")]),
        _declencheur('trg_cpt_plan_replace', 'BEFORE INSERT', 'cpt_plan',
                     "EXISTS (SELECT 1 FROM cpt_plan p WHERE p.id_societe = NEW.id_societe AND p.compte = NEW.compte) "
                     f"AND {_utilise_compte('NEW')}",
                     [("Ce compte est utilisé par des écritures : il ne se remplace pas", "1")]),
        _declencheur('trg_cpt_jnl_libelle', 'BEFORE UPDATE OF libelle', 'cpt_journaux',
                     f"NEW.libelle IS NOT OLD.libelle AND {_utilise_journal('OLD', True)}",
                     [("Ce journal est utilisé par des écritures validées : son libellé ne change plus", "1")]),
        _declencheur('trg_cpt_jnl_replace', 'BEFORE INSERT', 'cpt_journaux',
                     "EXISTS (SELECT 1 FROM cpt_journaux j WHERE j.id_societe = NEW.id_societe AND j.code = NEW.code) "
                     f"AND {_utilise_journal('NEW')}",
                     [("Ce journal est utilisé par des écritures : il ne se remplace pas", "1")]),
        _declencheur('trg_cpt_tie_libelle', 'BEFORE UPDATE OF libelle, type', 'cpt_tiers',
                     "(NEW.libelle IS NOT OLD.libelle OR NEW.type IS NOT OLD.type) AND "
                     f"{_utilise_tiers('OLD', True)}",
                     [("Ce tiers est utilisé par des écritures validées : son libellé et son type ne changent plus",
                       "1")]),
        _declencheur('trg_cpt_tie_replace', 'BEFORE INSERT', 'cpt_tiers',
                     "EXISTS (SELECT 1 FROM cpt_tiers t WHERE t.id_societe = NEW.id_societe AND t.code = NEW.code) "
                     f"AND {_utilise_tiers('NEW')}",
                     [("Ce tiers est utilisé par des écritures : il ne se remplace pas", "1")]),
        _declencheur('trg_cpt_plan_delete', 'BEFORE DELETE', 'cpt_plan', _utilise_compte('OLD'),
                     [("Ce compte est utilisé par des écritures : il ne se supprime pas, désactivez-le", "1")]),
        _declencheur('trg_cpt_plan_cle', 'BEFORE UPDATE OF id_societe, compte', 'cpt_plan',
                     f"(NEW.id_societe IS NOT OLD.id_societe OR NEW.compte IS NOT OLD.compte) AND "
                     f"({_utilise_compte('OLD')} OR {_utilise_compte('NEW')})",
                     [("Ce compte est utilisé par des écritures : son numéro ne change pas (et aucun compte ne prend le "
                       "numéro d'un compte utilisé)", "1")]),
        _declencheur('trg_cpt_jnl_delete', 'BEFORE DELETE', 'cpt_journaux',
                     "EXISTS (SELECT 1 FROM cpt_ecritures e WHERE e.id_societe = OLD.id_societe "
                     "AND e.journal = OLD.code)",
                     [("Ce journal est utilisé par des écritures : il ne se supprime pas", "1")]),
        _declencheur('trg_cpt_jnl_cle', 'BEFORE UPDATE OF id_societe, code', 'cpt_journaux',
                     "(NEW.id_societe IS NOT OLD.id_societe OR NEW.code IS NOT OLD.code) AND "
                     "(EXISTS (SELECT 1 FROM cpt_ecritures e WHERE e.id_societe = OLD.id_societe "
                     f"AND e.journal = OLD.code) OR {_utilise_journal('NEW')})",
                     [("Ce journal est utilisé par des écritures : son code ne change pas (et aucun journal ne prend le "
                       "code d'un journal utilisé)", "1")]),
        _declencheur('trg_cpt_tie_delete', 'BEFORE DELETE', 'cpt_tiers',
                     "EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
                     "WHERE e.id_societe = OLD.id_societe AND l.compaux_num = OLD.code)",
                     [("Ce tiers est utilisé par des écritures : il ne se supprime pas", "1")]),
        _declencheur('trg_cpt_tie_cle', 'BEFORE UPDATE OF id_societe, code', 'cpt_tiers',
                     "(NEW.id_societe IS NOT OLD.id_societe OR NEW.code IS NOT OLD.code) AND "
                     "(EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
                     f"WHERE e.id_societe = OLD.id_societe AND l.compaux_num = OLD.code) OR {_utilise_tiers('NEW')})",
                     [("Ce tiers est utilisé par des écritures : son code ne change pas (et aucun tiers ne prend le code "
                       "d'un tiers utilisé)", "1")]),
        _declencheur('trg_cpt_clo_update', 'BEFORE UPDATE', 'cpt_clotures', None,
                     [("Une clôture enregistrée est intangible", "1")]),

        _declencheur('trg_cpt_clo_delete', 'BEFORE DELETE', 'cpt_clotures', None,
                     [("Une clôture enregistrée est intangible",
                       f"NOT ({_dernier_geste('OLD.id_exercice')} IS 'levee' AND EXISTS (SELECT 1 FROM "
                       "exercices_comptables x WHERE x.id_exercice = OLD.id_exercice AND x.statut = 'clos'))")]),
        _declencheur('trg_cpt_clo_replace', 'BEFORE INSERT', 'cpt_clotures',
                     "EXISTS (SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = NEW.id_exercice)",
                     [("Une clôture enregistrée est intangible", "1")]),
    ]

def _controles_rattachement():
    """Documentation retirée de la version publique."""
    return [
        ("Rattachement refusé : ce compte est absent du plan de cette entité",
         "NOT EXISTS (SELECT 1 FROM cpt_plan p WHERE p.id_societe = NEW.id_societe AND p.compte = NEW.compte)"),
        ("Rattachement refusé : ce bien n'existe pas ou n'appartient pas à cette entité",
         "NEW.id_bien IS NOT NULL AND NOT EXISTS (SELECT 1 FROM biens b WHERE b.id_bien = NEW.id_bien "
         "AND b.id_societe = NEW.id_societe)"),
        ("Rattachement refusé : cet associé n'existe pas ou n'appartient pas à cette entité",
         "NEW.id_associe IS NOT NULL AND NOT EXISTS (SELECT 1 FROM associes a WHERE a.id_associe = NEW.id_associe "
         "AND a.id_societe = NEW.id_societe)"),
    ]

def _declencheurs_plan_cabinet():
    """Documentation retirée de la version publique."""
    cle_changee = ("(NEW.id_societe IS NOT OLD.id_societe OR NEW.compte IS NOT OLD.compte "
                   "OR NEW.compte_pcg IS NOT OLD.compte_pcg)")
    plan_present = ("EXISTS (SELECT 1 FROM cpt_plan p WHERE p.id_societe = {0}.id_societe AND p.compte = {0}.compte)")
    return [
        _declencheur('trg_cpt_pas_plan', 'BEFORE INSERT', 'cpt_passage_pcg', None,
                     [("Passage PCG refusé : ce compte est absent du plan de cette entité",
                       "NOT EXISTS (SELECT 1 FROM cpt_plan p WHERE p.id_societe = NEW.id_societe "
                       "AND p.compte = NEW.compte)")]),
        _declencheur('trg_cpt_pas_update', 'BEFORE UPDATE OF id_societe, compte, compte_pcg', 'cpt_passage_pcg',

                     f"{cle_changee} AND ({_utilise_compte('OLD', True)} OR {_utilise_compte('NEW', True)})",
                     [("Ce compte porte des écritures validées : son compte PCG de passage ne change plus", "1")]),
        _declencheur('trg_cpt_pas_delete', 'BEFORE DELETE', 'cpt_passage_pcg',
                     f"{plan_present.format('OLD')} AND {_utilise_compte('OLD', True)}",
                     [("Ce compte porte des écritures validées : son compte PCG de passage ne se supprime pas", "1")]),
        _declencheur('trg_cpt_pas_replace', 'BEFORE INSERT', 'cpt_passage_pcg',
                     "EXISTS (SELECT 1 FROM cpt_passage_pcg x WHERE x.id_societe = NEW.id_societe "
                     f"AND x.compte = NEW.compte) AND {_utilise_compte('NEW', True)}",
                     [("Ce compte porte des écritures validées : son compte PCG de passage ne se remplace pas", "1")]),
        _declencheur('trg_cpt_rat_insert', 'BEFORE INSERT', 'cpt_rattachements', None, _controles_rattachement()),
        _declencheur('trg_cpt_rat_update', 'BEFORE UPDATE', 'cpt_rattachements', None, _controles_rattachement()),

        ('trg_cpt_plan_apres_delete',
         "CREATE TRIGGER IF NOT EXISTS trg_cpt_plan_apres_delete\nAFTER DELETE ON cpt_plan\nBEGIN\n"
         "    DELETE FROM cpt_passage_pcg WHERE id_societe = OLD.id_societe AND compte = OLD.compte;\n"
         "    DELETE FROM cpt_rattachements WHERE id_societe = OLD.id_societe AND compte = OLD.compte;\nEND"),
        ('trg_cpt_plan_apres_cle',
         "CREATE TRIGGER IF NOT EXISTS trg_cpt_plan_apres_cle\nAFTER UPDATE OF id_societe, compte ON cpt_plan\n"
         "WHEN NEW.id_societe IS NOT OLD.id_societe OR NEW.compte IS NOT OLD.compte\nBEGIN\n"
         "    UPDATE cpt_passage_pcg SET id_societe = NEW.id_societe, compte = NEW.compte "
         "WHERE id_societe = OLD.id_societe AND compte = OLD.compte;\n"
         "    UPDATE cpt_rattachements SET id_societe = NEW.id_societe, compte = NEW.compte "
         "WHERE id_societe = OLD.id_societe AND compte = OLD.compte;\nEND"),
    ]

def _declencheurs_journal_clotures():
    """Documentation retirée de la version publique."""
    dernier = _dernier_geste('NEW.id_exercice')
    exercice = "(SELECT {0} FROM exercices_comptables x WHERE x.id_exercice = NEW.id_exercice)"
    return [
        _declencheur('trg_cpt_jcl_update', 'BEFORE UPDATE', 'cpt_journal_clotures', None,
                     [("Une trace de cloture ne se modifie pas", "1")]),
        _declencheur('trg_cpt_jcl_delete', 'BEFORE DELETE', 'cpt_journal_clotures', None,
                     [("Une trace de cloture ne se supprime pas", "1")]),

        _declencheur('trg_cpt_jcl_id_pris', 'BEFORE INSERT', 'cpt_journal_clotures',
                     "NEW.id > 0 AND NEW.id <= (SELECT COALESCE(MAX(id), 0) FROM cpt_journal_clotures)",
                     [("Une trace de cloture ne se remplace pas", "1")]),
        _declencheur('trg_cpt_jcl_coherence', 'BEFORE INSERT', 'cpt_journal_clotures', None, [
            ("Une trace de cloture porte sur un exercice de son entite",
             "NOT EXISTS (SELECT 1 FROM exercices_comptables x WHERE x.id_exercice = NEW.id_exercice "
             "AND x.id_societe = NEW.id_societe)"),
            ("Une trace de cloture exige la cloture enregistree de l exercice",
             "NOT EXISTS (SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = NEW.id_exercice)"),
            ("Une trace de cloture copie exactement la cloture enregistree",
             "EXISTS (SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = NEW.id_exercice AND ("
             "NEW.date_cloture IS NOT c.date_cloture OR NEW.total_debit IS NOT c.total_debit "
             "OR NEW.total_credit IS NOT c.total_credit OR NEW.nb_ecritures IS NOT c.nb_ecritures "
             "OR NEW.empreinte_registre IS NOT c.empreinte))"),
        ]),
        _declencheur('trg_cpt_jcl_verrouillage', 'BEFORE INSERT', 'cpt_journal_clotures', "NEW.geste = 'verrouillage'", [
            ("Verrouillage refuse : l exercice doit etre ouvert",
             "COALESCE(" + exercice.format('x.statut') + ", '') <> 'ouvert'"),
            ("Verrouillage refuse : le dernier geste de l exercice doit etre une levee du verrou",
             f"{dernier} IS NOT NULL AND {dernier} IS NOT 'levee'"),
        ]),
        _declencheur('trg_cpt_jcl_arrete', 'BEFORE INSERT', 'cpt_journal_clotures', "NEW.geste = 'arrete'", [
            ("Arrete refuse : l exercice doit etre verrouille",
             "COALESCE(" + exercice.format('x.statut') + ", '') <> 'clos'"),
            ("Arrete refuse : le dernier geste de l exercice doit etre un verrouillage",
             f"{dernier} IS NOT 'verrouillage'"),
            ("Arrete refuse : la date doit suivre la fin de l exercice",
             "NOT (NEW.date_arrete > COALESCE(" + exercice.format('x.date_fin') + ", '9999-12-31'))"),
            ("Arrete refuse : la date ne peut pas etre posterieure a la trace",
             "NOT (NEW.date_arrete <= substr(NEW.horodatage, 1, 10))"),
        ]),
        _declencheur('trg_cpt_jcl_levee', 'BEFORE INSERT', 'cpt_journal_clotures', "NEW.geste = 'levee'", [
            ("Levee refusee : l exercice doit etre verrouille",
             "COALESCE(" + exercice.format('x.statut') + ", '') <> 'clos'"),
            ("Levee refusee : le dernier geste de l exercice doit etre un verrouillage",
             f"{dernier} IS NOT 'verrouillage'"),
            ("Levee refusee : les comptes sont arretes",
             "EXISTS (SELECT 1 FROM cpt_journal_clotures j WHERE j.id_exercice = NEW.id_exercice AND j.geste = 'arrete')"),
        ]),
    ]

def declencheurs():
    """Documentation retirée de la version publique."""
    return (_declencheurs_ecritures() + _declencheurs_lignes() + _declencheurs_exercices()
            + _declencheurs_referentiels() + _declencheurs_plan_cabinet() + _declencheurs_journal_clotures())

DECLENCHEURS_ATTENDUS = tuple(nom for nom, _sql in declencheurs())

DECLENCHEURS_EXERCICES = tuple(nom for nom, _sql in _declencheurs_exercices())

def normaliser_sql(sql):
    """Documentation retirée de la version publique."""
    return re.sub(r'\s+', ' ', (sql or '').replace('IF NOT EXISTS ', '', 1)).strip()

def declencheurs_ecart(conn):
    """Documentation retirée de la version publique."""
    en_base = {ligne[0]: ligne[1] for ligne in
               conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall()}
    ecarts = []
    for nom, sql in declencheurs():
        if nom not in en_base:
            ecarts.append((nom, 'absent'))
        elif normaliser_sql(en_base[nom]) != normaliser_sql(sql):
            ecarts.append((nom, 'modifie'))
    return ecarts

def poser_declencheurs(conn):
    """Documentation retirée de la version publique."""
    ecarts = dict(declencheurs_ecart(conn))

    conn.execute("SAVEPOINT poser_declencheurs_cpt")
    try:

        for sql in DDL_JOURNAL_CLOTURES:
            conn.execute(sql)
        for nom, sql in declencheurs():
            if ecarts.get(nom) == 'modifie':
                conn.execute(f"DROP TRIGGER {nom}")
            conn.execute(sql)
    except BaseException:
        conn.execute("ROLLBACK TO poser_declencheurs_cpt")
        conn.execute("RELEASE poser_declencheurs_cpt")
        raise
    conn.execute("RELEASE poser_declencheurs_cpt")

def reposer_si_registre(conn):
    """Documentation retirée de la version publique."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'cpt_ecritures'").fetchone():
        poser_declencheurs(conn)

_UTILISE = ("EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
            "WHERE e.id_societe = :soc AND l.compte = :cpt)")
_UTILISE_VALIDEE = ("EXISTS (SELECT 1 FROM cpt_lignes l JOIN cpt_ecritures e ON e.id_ecriture = l.id_ecriture "
                    "WHERE e.statut = 'validee' AND e.id_societe = :soc AND l.compte = :cpt)")
_RATTACHEMENTS = {'bien': ('id_bien', 'biens'), 'associe': ('id_associe', 'associes')}

def _ligne_existe(conn, condition, params):
    return conn.execute(f"SELECT {condition}", params).fetchone()[0] == 1

def _aligner_plan(conn, id_societe, plan, bilan):
    """Documentation retirée de la version publique."""
    journal = logging.getLogger(__name__)
    cible = {c.numero: c for c in plan}

    conn.execute("INSERT OR IGNORE INTO cpt_entites (id_societe, partie_double) SELECT ?, 1 "
                 "WHERE NOT EXISTS (SELECT 1 FROM cpt_entites WHERE id_societe = ?)", (id_societe, id_societe))
    for code, libelle in JOURNAUX_DEFAUT:
        conn.execute("INSERT OR IGNORE INTO cpt_journaux (id_societe, code, libelle) SELECT ?, ?, ? "
                     "WHERE NOT EXISTS (SELECT 1 FROM cpt_journaux WHERE id_societe = ? AND code = ?)",
                     (id_societe, code, libelle, id_societe, code))

    for (compte,) in conn.execute("SELECT compte FROM cpt_plan WHERE id_societe = ? AND origine = 'pcg' AND actif = 1 "
                                  "ORDER BY compte", (id_societe,)).fetchall():
        if compte in cible:
            continue
        p = {'soc': id_societe, 'cpt': compte}
        if _ligne_existe(conn, _UTILISE, p):
            bilan['intouches'].append(compte)
            journal.warning("Plan de comptes : le compte %s de l'entité %s n'est plus au plan du cabinet mais porte des "
                            "écritures : laissé en place.", compte, id_societe)
            continue
        conn.execute("UPDATE cpt_plan SET actif = 0 WHERE id_societe = :soc AND compte = :cpt", p)
        bilan['desactives'] += 1

    for c in plan:
        p = {'soc': id_societe, 'cpt': c.numero}
        existant = conn.execute("SELECT libelle, origine FROM cpt_plan WHERE id_societe = ? AND compte = ?",
                                (id_societe, c.numero)).fetchone()
        if existant is None:

            cur = conn.execute("INSERT INTO cpt_plan (id_societe, compte, libelle, actif, origine) "
                               "VALUES (?, ?, ?, 1, 'pcg')", (id_societe, c.numero, c.libelle))
            bilan['inseres'] += cur.rowcount
        elif existant[1] != 'pcg':

            bilan['intouches'].append(c.numero)
            journal.warning("Plan de comptes : le compte %s de l'entité %s a été ajouté par le bailleur : laissé tel quel "
                            "(ni libellé, ni passage PCG, ni rattachement).", c.numero, id_societe)
            continue
        elif existant[0] != c.libelle:

            if _ligne_existe(conn, _UTILISE_VALIDEE, p):
                bilan['intouches'].append(c.numero)
                journal.warning("Plan de comptes : le compte %s de l'entité %s porte des écritures validées : libellé conservé "
                                "(« %s », le plan du cabinet dit « %s »).", c.numero, id_societe, existant[0], c.libelle)
            else:
                cur = conn.execute("UPDATE cpt_plan SET libelle = ? WHERE id_societe = ? AND compte = ? "
                                   "AND origine = 'pcg' AND libelle <> ?", (c.libelle, id_societe, c.numero, c.libelle))
                bilan['libelles'] += cur.rowcount

        cur = conn.execute("INSERT INTO cpt_passage_pcg (id_societe, compte, compte_pcg, niveau, question) "
                           "SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM cpt_passage_pcg "
                           "WHERE id_societe = ? AND compte = ?)",
                           (id_societe, c.numero, c.pcg, c.niveau, c.question, id_societe, c.numero))
        if cur.rowcount:
            bilan['passages'] += 1
        else:
            pcg_actuel = conn.execute("SELECT compte_pcg FROM cpt_passage_pcg WHERE id_societe = ? AND compte = ?",
                                      (id_societe, c.numero)).fetchone()[0]
            modifie = conn.execute("UPDATE cpt_passage_pcg SET niveau = ?, question = ? WHERE id_societe = ? "
                                   "AND compte = ? AND (niveau IS NOT ? OR question IS NOT ?)",
                                   (c.niveau, c.question, id_societe, c.numero, c.niveau, c.question)).rowcount
            if pcg_actuel != c.pcg:
                if _ligne_existe(conn, _UTILISE_VALIDEE, p):
                    bilan['intouches'].append(c.numero)
                    journal.warning("Plan de comptes : le compte %s de l'entité %s porte des écritures validées : "
                                    "compte PCG de passage conservé (%s, le plan du cabinet dit %s).",
                                    c.numero, id_societe, pcg_actuel, c.pcg)
                else:
                    modifie += conn.execute("UPDATE cpt_passage_pcg SET compte_pcg = ? WHERE id_societe = ? "
                                            "AND compte = ?", (c.pcg, id_societe, c.numero)).rowcount
            if modifie:
                bilan['passages'] += 1

        for type_, identifiant in c.rattachements:
            colonne, table = _RATTACHEMENTS[type_]
            cur = conn.execute(
                f"INSERT INTO cpt_rattachements (id_societe, compte, {colonne}) SELECT ?, ?, ? "
                f"WHERE EXISTS (SELECT 1 FROM {table} WHERE {colonne} = ? AND id_societe = ?) "
                f"AND NOT EXISTS (SELECT 1 FROM cpt_rattachements WHERE id_societe = ? AND compte = ? AND {colonne} = ?)",
                (id_societe, c.numero, identifiant, identifiant, id_societe, id_societe, c.numero, identifiant))
            bilan['rattaches'] += cur.rowcount
            if not cur.rowcount and not _ligne_existe(
                    conn, f"EXISTS (SELECT 1 FROM cpt_rattachements WHERE id_societe = :soc AND compte = :cpt "
                          f"AND {colonne} = :ident)", {**p, 'ident': identifiant}):
                bilan['non_rattaches'].append((c.numero, identifiant))
                journal.warning("Plan de comptes : %s %s absent de l'entité %s : compte %s non rattaché.",
                                'bien' if type_ == 'bien' else 'associé', identifiant, id_societe, c.numero)

MESSAGE_OUVERTURE_COMPTABILITE_ECHOUEE = (
    "La société n'a pas été enregistrée : l'ouverture de sa comptabilité a échoué. "
    "Réessayez ; si l'erreur revient, notez ce message."
)

def aligner_entite(conn, id_societe, regime, forme_juridique=''):
    """Documentation retirée de la version publique."""
    bilan = {'inseres': 0, 'supprimes': 0, 'desactives': 0, 'libelles': 0, 'passages': 0, 'rattaches': 0,
             'intouches': [], 'non_rattaches': [], 'a_reclasser': []}
    plan = plan_pour_entite(id_societe, regime, forme_juridique)
    if plan is None:
        if conn.execute("SELECT 1 FROM cpt_entites WHERE id_societe = ?", (id_societe,)).fetchone():
            logging.getLogger(__name__).warning(
                "Plan de comptes : l'entité %s tient déjà un registre mais son régime (« %s », « %s ») ne donne plus de "
                "profil : plan laissé tel quel, rien n'est modifié.", id_societe, regime, forme_juridique)
        _recenser_comptes_supprimes(conn, id_societe, bilan)
        return bilan

    conn.execute("SAVEPOINT aligner_plan_cpt")
    try:
        _aligner_plan(conn, id_societe, plan, bilan)
    except BaseException:
        conn.execute("ROLLBACK TO aligner_plan_cpt")
        conn.execute("RELEASE aligner_plan_cpt")
        raise
    conn.execute("RELEASE aligner_plan_cpt")
    _recenser_comptes_supprimes(conn, id_societe, bilan)
    return bilan

def _recenser_comptes_supprimes(conn, id_societe, bilan):
    """Documentation retirée de la version publique."""
    for compte, id_ecriture, numero in comptes_supprimes_herites(conn, id_societe):
        bilan['a_reclasser'].append((compte, id_ecriture, numero))
        logging.getLogger(__name__).warning(
            "Plan de comptes ANC 2022-06 : écriture validée n° %s (id %s) de l'entité %s à reclasser : elle porte le compte "
            "%s, supprimé pour un exercice ouvert depuis le 01/01/2025, et ne peut plus être contrepassée dans cet exercice. %s",
            numero, id_ecriture, id_societe, compte, ISSUE_ECRITURE_HERITEE)

def ensemencer_entite(conn, id_societe, regime, forme_juridique=''):
    """Documentation retirée de la version publique."""
    return aligner_entite(conn, id_societe, regime, forme_juridique)['inseres']

def rattachements_entite(conn, id_societe):
    """Documentation retirée de la version publique."""
    resultat = {}
    for compte, id_bien in conn.execute(
            "SELECT r.compte, r.id_bien FROM cpt_rattachements r JOIN biens b ON b.id_bien = r.id_bien "
            "AND b.id_societe = r.id_societe WHERE r.id_societe = ? ORDER BY r.compte, r.id_bien", (id_societe,)):
        resultat.setdefault(compte, {'biens': [], 'associes': []})['biens'].append(id_bien)
    for compte, id_associe in conn.execute(
            "SELECT r.compte, r.id_associe FROM cpt_rattachements r JOIN associes a ON a.id_associe = r.id_associe "
            "AND a.id_societe = r.id_societe WHERE r.id_societe = ? ORDER BY r.compte, r.id_associe", (id_societe,)):
        resultat.setdefault(compte, {'biens': [], 'associes': []})['associes'].append(id_associe)
    return resultat

def rattachements_a_revoir(conn, id_societe):
    """Documentation retirée de la version publique."""
    lignes = conn.execute(
        "SELECT r.compte, 'bien', r.id_bien FROM cpt_rattachements r WHERE r.id_societe = ? AND r.id_bien IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM biens b WHERE b.id_bien = r.id_bien AND b.id_societe = r.id_societe) "
        "UNION ALL "
        "SELECT r.compte, 'associe', r.id_associe FROM cpt_rattachements r WHERE r.id_societe = ? "
        "AND r.id_associe IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM associes a WHERE a.id_associe = r.id_associe AND a.id_societe = r.id_societe) "
        "ORDER BY 1, 2, 3", (id_societe, id_societe)).fetchall()
    return [tuple(ligne) for ligne in lignes]

def migrer_plan_cabinet(conn):
    """Documentation retirée de la version publique."""
    for sql in DDL_TABLES:
        conn.execute(sql)
    poser_declencheurs(conn)
    for ligne in conn.execute("SELECT id_societe, regime_fiscal, forme_juridique FROM societes").fetchall():
        bilan = aligner_entite(conn, ligne[0], ligne[1], ligne[2])
        if any(bilan[cle] for cle in ('inseres', 'desactives', 'libelles', 'passages', 'rattaches')):
            logging.getLogger(__name__).info(
                "Plan de comptes du cabinet (C1-c), entité %s : %d insérés, %d désactivés, %d libellés changés, "
                "%d passages PCG, %d rattachements, %d laissés en place, %d non rattachés.", ligne[0],
                bilan['inseres'], bilan['desactives'], bilan['libelles'], bilan['passages'], bilan['rattaches'],
                len(bilan['intouches']), len(bilan['non_rattaches']))

MIGRATION_ID_CPT1 = '20261108_cpt1_plan_anc_2022_06'

def migrer_cpt1_plan_anc(conn):
    """Documentation retirée de la version publique."""
    poser_declencheurs(conn)
    for ligne in conn.execute("SELECT s.id_societe, s.regime_fiscal, s.forme_juridique FROM societes s "
                              "JOIN cpt_entites c ON c.id_societe = s.id_societe ORDER BY s.id_societe").fetchall():
        bilan = aligner_entite(conn, ligne[0], ligne[1], ligne[2])
        if any(bilan[cle] for cle in ('inseres', 'desactives', 'libelles', 'passages', 'rattaches')):
            logging.getLogger(__name__).info(
                "Plan de comptes ANC 2022-06 (CPT-1), entité %s : %d insérés, %d désactivés, %d libellés changés, "
                "%d passages PCG, %d rattachements, %d laissés en place, %d non rattachés.", ligne[0],
                bilan['inseres'], bilan['desactives'], bilan['libelles'], bilan['passages'], bilan['rattaches'],
                len(bilan['intouches']), len(bilan['non_rattaches']))

def migrer_registre_cpt(conn):
    """Documentation retirée de la version publique."""
    for sql in DDL_TABLES:
        conn.execute(sql)
    poser_declencheurs(conn)
    for ligne in conn.execute("SELECT id_societe, regime_fiscal, forme_juridique FROM societes").fetchall():
        ensemencer_entite(conn, ligne[0], ligne[1], ligne[2])

    for ligne in conn.execute("SELECT x.id_exercice, x.id_societe FROM exercices_comptables x "
                              "WHERE x.statut = 'clos' AND NOT EXISTS "
                              "(SELECT 1 FROM cpt_clotures c WHERE c.id_exercice = x.id_exercice)").fetchall():
        logging.getLogger(__name__).warning(
            "Registre comptable (C1-a) : l'exercice %s de l'entité %s est déjà « clos » sans ligne de clôture "
            "(anomalie héritée, non modifiée).", ligne[0], ligne[1])

MIGRATION_ID_CPT4B = '20261111_cpt4b_journal_clotures'

def migrer_cpt4b_journal_clotures(conn):
    """Documentation retirée de la version publique."""
    poser_declencheurs(conn)

MIGRATION_ID_REG1 = '20261205_reg1_registre_societes_creees'

def migrer_reg1_registre_manquant(conn):
    """Documentation retirée de la version publique."""
    for ligne in conn.execute("SELECT s.id_societe, s.regime_fiscal, s.forme_juridique FROM societes s "
                              "WHERE NOT EXISTS (SELECT 1 FROM cpt_entites c WHERE c.id_societe = s.id_societe) "
                              "ORDER BY s.id_societe").fetchall():
        if profil_pour(ligne[1], ligne[2]) is not None:
            ensemencer_entite(conn, ligne[0], ligne[1], ligne[2])
