"""Documentation retirée de la version publique."""
import json
import re
import sqlite3
import statistics
import unicodedata
from datetime import date

from db.core import get_db_context, fetchall, fetchone

MAX_LIGNES_COLLAGE = 600
TOLERANCE_CENTIMES = 1
RAPPORT_TROU = 1.5
NB_AVERTISSEMENTS_MAX = 5

MIGRATION_ID = '20261020_emprunts'

PREFIXE_BIEN_AVEC_EMPRUNT = 'Garde base : ce bien porte un emprunt de sa société actuelle.'
MESSAGE_BIEN_AVEC_EMPRUNT = (PREFIXE_BIEN_AVEC_EMPRUNT + " Rattachez d'abord l'emprunt à toute la société "
                             "(écran Emprunts, « Modifier »), ou supprimez-le, puis changez la société du bien.")

class RefusEmprunt(ValueError):
    """Documentation retirée de la version publique."""

    def __init__(self, message, erreurs=None):
        super().__init__(message)
        self.message = message
        self.erreurs = list(erreurs or [])

def migrer_emprunts(conn):
    """Documentation retirée de la version publique."""
    conn.execute('''CREATE TABLE IF NOT EXISTS emprunts (
        id_emprunt       INTEGER PRIMARY KEY AUTOINCREMENT,
        id_societe       TEXT NOT NULL REFERENCES societes(id_societe) ON UPDATE CASCADE,
        id_bien          TEXT NULL REFERENCES biens(id_bien) ON UPDATE CASCADE,
        libelle          TEXT NOT NULL CHECK (trim(libelle) <> ''),
        preteur          TEXT NOT NULL DEFAULT '',
        capital_emprunte INTEGER NOT NULL CHECK (capital_emprunte > 0),
        cree_le          TEXT NOT NULL DEFAULT (datetime('now','localtime'))
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS emprunt_echeances (
        id_echeance   INTEGER PRIMARY KEY AUTOINCREMENT,
        id_emprunt    INTEGER NOT NULL REFERENCES emprunts(id_emprunt) ON DELETE RESTRICT,
        date_echeance TEXT NOT NULL
            CHECK (date_echeance GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
        capital       INTEGER NOT NULL CHECK (capital >= 0),
        interets      INTEGER NOT NULL CHECK (interets >= 0),
        assurance     INTEGER NOT NULL DEFAULT 0 CHECK (assurance >= 0),
        restant_du    INTEGER NULL CHECK (restant_du IS NULL OR restant_du >= 0),
        UNIQUE (id_emprunt, date_echeance)
    )''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_emprunts_societe_bien ON emprunts(id_societe, id_bien)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_emprunt_echeances_date '
                 'ON emprunt_echeances(id_emprunt, date_echeance)')

    corps = ("WHEN NEW.id_bien IS NOT NULL AND "
             "(SELECT id_societe FROM biens WHERE id_bien = NEW.id_bien) IS NOT NEW.id_societe "
             "BEGIN SELECT RAISE(ABORT, 'Garde base : le bien de cet emprunt appartient à une autre société.'); END")
    conn.execute('CREATE TRIGGER IF NOT EXISTS trg_emprunts_bien_meme_societe_ins '
                 'BEFORE INSERT ON emprunts ' + corps)
    conn.execute('CREATE TRIGGER IF NOT EXISTS trg_emprunts_bien_meme_societe_upd '
                 'BEFORE UPDATE OF id_societe, id_bien ON emprunts ' + corps)

    conn.execute('CREATE TRIGGER IF NOT EXISTS trg_biens_societe_avec_emprunt BEFORE UPDATE OF id_societe ON biens '
                 'WHEN EXISTS (SELECT 1 FROM emprunts WHERE id_bien = NEW.id_bien AND id_societe IS NOT NEW.id_societe) '
                 "BEGIN SELECT RAISE(ABORT, '" + MESSAGE_BIEN_AVEC_EMPRUNT.replace("'", "''") + "'); END")

def date_fr(iso):
    """Documentation retirée de la version publique."""
    if not iso:
        return ''
    annee, mois, jour = str(iso).split('-')
    return f'{jour}/{mois}/{annee}'

def _euros(centimes):
    from helpers import montant_fr
    return montant_fr(centimes)

def montant_saisi_en_centimes(texte):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    propre = str(texte if texte is not None else '').replace('€', '')
    for espace in (' ', ' ', ' ', ' '):
        propre = propre.replace(espace, '')
    propre = propre.strip()
    if propre in ('-', '–', '—'):
        return 0
    if not re.fullmatch(r'[+-]?[\d.,]+', propre) or not any(c.isdigit() for c in propre):
        return None
    corps = propre.lstrip('+-')
    if len(re.findall(r'[.,]', corps)) == 1 and re.search(r'[.,]\d{3,}$', corps):
        return None
    if '.' in corps and ',' in corps and not re.fullmatch(r'\d{1,2}', re.split(r'[.,]', corps)[-1]):
        return None

    signe = '-' if propre.startswith('-') else ''
    if corps[:1] in ('.', ','):
        corps = '0' + corps
    if corps[-1:] in ('.', ','):
        corps = corps + '0'
    return euros_to_cents_ou_none(signe + corps)

def _compact(texte):
    sans_accent = ''.join(c for c in unicodedata.normalize('NFD', str(texte or ''))
                          if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]', '', sans_accent.lower())

_RE_NUMERO_ECHEANCE = re.compile(r'^(?:(?:n|no|num|numero|nb|nombre|rang)(?:de|del|dela|d)?echeance'
                                 r'|echeance(?:n|no|num|numero)\d*$|rang)')

def role_colonne(titre):
    """Documentation retirée de la version publique."""
    t = _compact(titre)
    if not t:
        return None

    if 'restant' in t or 'crd' in t or 'capitaldu' in t:
        return 'restant_du'
    if 'date' in t or 'echeancedu' in t:
        return 'date'

    if 'horsassurance' in t or 'sansassurance' in t:
        return 'total_hors_assurance'
    mot_total = 'echeance' in t or 'mensualite' in t or 'total' in t

    if mot_total and ('capital' in t or 'interet' in t):
        brut = str(titre).lower()
        if ('capital' in t and 'interet' in t) or any(c in brut for c in ('+', '&', ' et ')):
            return 'total'
    if 'interet' in t:
        return 'interets'
    if 'assurance' in t and not mot_total:
        return 'assurance'
    if 'capital' in t or 'amortissement' in t:
        return 'capital'
    if _RE_NUMERO_ECHEANCE.match(t):
        return None
    if mot_total or 'avecassurance' in t or 'ttc' in t:
        return 'total'
    return None

LIBELLES_ROLES = {'date': 'date', 'capital': 'capital', 'interets': 'intérêts', 'assurance': 'assurance',
                  'restant_du': 'restant dû', 'total': 'échéance totale',
                  'total_hors_assurance': 'échéance hors assurance'}

def _lire_date(cellule):
    texte = cellule.strip()
    m = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', texte)
    try:
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', texte)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None
    return None

def analyser_collage(texte):
    """Documentation retirée de la version publique."""
    numerotees = [(i + 1, l) for i, l in enumerate((texte or '').splitlines()) if l.strip()]
    if not numerotees:
        raise RefusEmprunt("Le collage est vide : collez le tableau avec sa ligne de titres.")
    n_titres, ligne_titres = numerotees[0]
    if '\t' in ligne_titres:
        separateur = '\t'
    elif ';' in ligne_titres:
        separateur = ';'
    else:
        raise RefusEmprunt(f"Ligne {n_titres} : séparateur de colonnes introuvable. Copiez les colonnes depuis "
                           "Excel (tabulation) ou séparez-les par des points-virgules.")
    titres = [c.strip() for c in ligne_titres.split(separateur)]
    colonnes, ignorees = {}, []
    for index, titre in enumerate(titres):
        role = role_colonne(titre)
        if role is None:
            if titre:
                ignorees.append(titre)
            continue
        if role in colonnes:
            raise RefusEmprunt(f"Ligne {n_titres} : deux colonnes ont le même rôle ({LIBELLES_ROLES[role]}) : "
                               f"« {titres[colonnes[role]]} » et « {titre} ». Renommez ou retirez l'une des deux.")
        colonnes[role] = index
    manquantes = [LIBELLES_ROLES[r] for r in ('date', 'capital', 'interets') if r not in colonnes]
    if manquantes:
        raise RefusEmprunt(f"Ligne {n_titres} : colonne(s) obligatoire(s) introuvable(s) dans les titres : "
                           f"{', '.join(manquantes)}. Titres lus : {', '.join(t for t in titres if t) or 'aucun'}. "
                           + ("Renommez la colonne des dates en « Date ». " if 'date' in manquantes else '')
                           + "La première ligne collée doit être la ligne de titres.")
    corps = numerotees[1:]
    if not corps:
        raise RefusEmprunt(f"Ligne {n_titres} : aucune échéance sous la ligne de titres.")
    if len(corps) > MAX_LIGNES_COLLAGE:
        raise RefusEmprunt(f"{len(corps)} lignes collées : le maximum est {MAX_LIGNES_COLLAGE} par collage. "
                           "Collez le tableau en plusieurs fois (le collage s'ajoute aux échéances existantes).")

    erreurs, lignes, vues = [], [], {}
    for numero, brute in corps:
        cellules = brute.split(separateur)
        if len(cellules) > len(titres) and any(c.strip() for c in cellules[len(titres):]):
            erreurs.append(f"Ligne {numero} : {len(cellules)} colonnes pour {len(titres)} titres.")
            continue
        cellules += [''] * (len(titres) - len(cellules))

        def cellule(role):
            return cellules[colonnes[role]].strip() if role in colonnes else ''

        date_iso = _lire_date(cellule('date'))
        if date_iso is None:
            erreurs.append(f"Ligne {numero} : date illisible ou inexistante « {cellule('date')} » "
                           "(attendu JJ/MM/AAAA ou AAAA-MM-JJ).")
            continue
        montants, faute = {}, False
        for role in ('capital', 'interets', 'assurance', 'restant_du', 'total', 'total_hors_assurance'):
            brut = cellule(role)
            if role not in colonnes or (brut == '' and role in ('assurance', 'restant_du', 'total', 'total_hors_assurance')):
                montants[role] = 0 if role == 'assurance' else None
                continue
            valeur = montant_saisi_en_centimes(brut)
            if valeur is None:
                erreurs.append(f"Ligne {numero} : montant illisible « {brut} » dans la colonne "
                               f"{LIBELLES_ROLES[role]}.")
                faute = True
            elif valeur < 0:
                erreurs.append(f"Ligne {numero} : montant négatif « {brut} » dans la colonne "
                               f"{LIBELLES_ROLES[role]}.")
                faute = True
            else:
                montants[role] = valeur
        if faute:
            continue
        if date_iso in vues:
            erreurs.append(f"Ligne {numero} : la date {date_fr(date_iso)} figure déjà ligne {vues[date_iso]} "
                           "du collage.")
            continue
        vues[date_iso] = numero
        if montants['total'] is not None:
            somme = montants['capital'] + montants['interets'] + montants['assurance']
            if abs(montants['total'] - somme) > TOLERANCE_CENTIMES:
                erreurs.append(f"Ligne {numero} : l'échéance totale ({_euros(montants['total'])}) ne vaut pas "
                               f"capital + intérêts + assurance ({_euros(somme)}) : colonnes décalées ? "
                               "Recopiez le tableau avec ses titres.")
                continue
        if montants['total_hors_assurance'] is not None:
            somme = montants['capital'] + montants['interets']
            if abs(montants['total_hors_assurance'] - somme) > TOLERANCE_CENTIMES:
                erreurs.append(f"Ligne {numero} : l'échéance hors assurance "
                               f"({_euros(montants['total_hors_assurance'])}) ne vaut pas capital + intérêts "
                               f"({_euros(somme)}) : colonnes décalées ? Recopiez le tableau avec ses titres.")
                continue
        lignes.append({'ligne': numero, 'date': date_iso, 'capital': montants['capital'],
                       'interets': montants['interets'], 'assurance': montants['assurance'],
                       'restant_du': montants['restant_du']})
    if erreurs:
        affichees = erreurs[:8]
        if len(erreurs) > len(affichees):
            affichees.append(f"… et {len(erreurs) - len(affichees)} autre(s) ligne(s) refusée(s).")
        raise RefusEmprunt("Collage refusé, aucune échéance enregistrée. " + ' '.join(affichees), affichees)
    return {'lignes': lignes, 'ignorees': ignorees, 'sans_assurance': 'assurance' not in colonnes}

def _valider_emprunt(conn, id_societe, id_bien, libelle, capital):
    if not (libelle or '').strip():
        raise RefusEmprunt("Donnez un libellé à l'emprunt (par exemple « Prêt acquisition »).")
    if not isinstance(capital, int) or capital <= 0:
        raise RefusEmprunt("Le capital emprunté doit être un montant supérieur à zéro (par exemple 120 000,00).")
    if not conn.execute('SELECT 1 FROM societes WHERE id_societe=?', (id_societe,)).fetchone():
        raise RefusEmprunt("Société inconnue : choisissez la société depuis sa fiche.")
    if id_bien:
        bien = conn.execute('SELECT id_societe FROM biens WHERE id_bien=?', (id_bien,)).fetchone()
        if not bien:
            raise RefusEmprunt("Bien inconnu : choisissez un bien de cette société ou « toute la société ».")
        if bien['id_societe'] != id_societe:
            raise RefusEmprunt("Ce bien n'appartient pas à cette société : choisissez un bien de la société "
                               "ou « toute la société ».")

def _refus_integrite(exc):
    texte = str(exc)
    if texte.startswith('Garde base'):
        return RefusEmprunt(texte)
    return RefusEmprunt("Enregistrement refusé par la base (valeur hors limites) : rien n'a été écrit. "
                        "Vérifiez les montants et les dates.")

def creer_emprunt(id_societe, libelle, preteur, id_bien, capital_emprunte):
    """Documentation retirée de la version publique."""
    id_bien = (id_bien or '').strip() or None
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            _valider_emprunt(conn, id_societe, id_bien, libelle, capital_emprunte)
            curseur = conn.execute(
                'INSERT INTO emprunts (id_societe, id_bien, libelle, preteur, capital_emprunte) '
                'VALUES (?,?,?,?,?)',
                (id_societe, id_bien, libelle.strip(), (preteur or '').strip(), capital_emprunte))
            return curseur.lastrowid
    except sqlite3.IntegrityError as exc:
        raise _refus_integrite(exc) from exc

def modifier_emprunt(id_emprunt, libelle, preteur, id_bien, capital_emprunte):
    """Documentation retirée de la version publique."""
    id_bien = (id_bien or '').strip() or None
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            actuel = conn.execute('SELECT id_societe FROM emprunts WHERE id_emprunt=?', (id_emprunt,)).fetchone()
            if not actuel:
                raise RefusEmprunt("Emprunt introuvable.")
            _valider_emprunt(conn, actuel['id_societe'], id_bien, libelle, capital_emprunte)
            conn.execute('UPDATE emprunts SET libelle=?, preteur=?, id_bien=?, capital_emprunte=? '
                         'WHERE id_emprunt=?',
                         (libelle.strip(), (preteur or '').strip(), id_bien, capital_emprunte, id_emprunt))
    except sqlite3.IntegrityError as exc:
        raise _refus_integrite(exc) from exc

def ajouter_echeances(id_emprunt, lignes):
    """Documentation retirée de la version publique."""
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            if not conn.execute('SELECT 1 FROM emprunts WHERE id_emprunt=?', (id_emprunt,)).fetchone():
                raise RefusEmprunt("Emprunt introuvable.")
            existantes = {r[0] for r in conn.execute(
                'SELECT date_echeance FROM emprunt_echeances WHERE id_emprunt=?', (id_emprunt,))}
            deja = [l for l in lignes if l['date'] in existantes]
            if deja:
                erreurs = [f"Ligne {l.get('ligne', '?')} : l'échéance du {date_fr(l['date'])} existe déjà pour "
                           "cet emprunt." for l in deja[:8]]
                raise RefusEmprunt("Collage refusé, aucune échéance enregistrée. " + ' '.join(erreurs)
                                   + " Retirez ces lignes du collage (ou supprimez le tableau pour le recoller).",
                                   erreurs)
            for l in lignes:
                conn.execute(
                    'INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets, assurance, '
                    'restant_du) VALUES (?,?,?,?,?,?)',
                    (id_emprunt, l['date'], l['capital'], l['interets'], l['assurance'], l['restant_du']))
            return len(lignes)
    except sqlite3.IntegrityError as exc:
        raise _refus_integrite(exc) from exc

def _tracer_suppression(conn, id_societe, entite_id, description, detail):
    conn.execute(
        'INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, '
        'est_automatique, id_societe) VALUES (?,?,?,?,?,0,?)',
        ('suppression', 'emprunt', str(entite_id), description,
         json.dumps(detail, ensure_ascii=False), id_societe))

def supprimer_tableau(id_emprunt, confirme):
    """Documentation retirée de la version publique."""
    if not confirme:
        raise RefusEmprunt("Cochez la case de confirmation pour supprimer le tableau : rien n'a été supprimé.")
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        emprunt = conn.execute('SELECT * FROM emprunts WHERE id_emprunt=?', (id_emprunt,)).fetchone()
        if not emprunt:
            raise RefusEmprunt("Emprunt introuvable.")
        lignes = conn.execute(
            'SELECT date_echeance, capital, interets, assurance, restant_du FROM emprunt_echeances '
            'WHERE id_emprunt=? ORDER BY date_echeance', (id_emprunt,)).fetchall()
        if not lignes:
            raise RefusEmprunt("Le tableau est déjà vide : il n'y a rien à supprimer.")
        conn.execute('DELETE FROM emprunt_echeances WHERE id_emprunt=?', (id_emprunt,))
        _tracer_suppression(
            conn, emprunt['id_societe'], id_emprunt,
            f"Suppression du tableau d'amortissement de l'emprunt « {emprunt['libelle']} » : "
            f"{len(lignes)} échéance(s) du {date_fr(lignes[0][0])} au {date_fr(lignes[-1][0])}.",
            {'emprunt': emprunt['libelle'], 'nb_echeances': len(lignes),
             'capital': sum(l[1] for l in lignes), 'interets': sum(l[2] for l in lignes),
             'assurance': sum(l[3] for l in lignes),
             'echeances': [list(l) for l in lignes]})
        return len(lignes)

def supprimer_emprunt(id_emprunt):
    """Documentation retirée de la version publique."""
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            emprunt = conn.execute('SELECT * FROM emprunts WHERE id_emprunt=?', (id_emprunt,)).fetchone()
            if not emprunt:
                raise RefusEmprunt("Emprunt introuvable.")
            nb = conn.execute('SELECT COUNT(*) FROM emprunt_echeances WHERE id_emprunt=?',
                              (id_emprunt,)).fetchone()[0]
            if nb:
                raise RefusEmprunt(f"Cet emprunt a encore {nb} échéance(s) : Supprimez d'abord le tableau.")
            conn.execute('DELETE FROM emprunts WHERE id_emprunt=?', (id_emprunt,))
            _tracer_suppression(
                conn, emprunt['id_societe'], id_emprunt,
                f"Suppression de l'emprunt « {emprunt['libelle']} » (sans échéance).",
                {'libelle': emprunt['libelle'], 'preteur': emprunt['preteur'], 'id_bien': emprunt['id_bien'],
                 'capital_emprunte': emprunt['capital_emprunte']})
            return emprunt['id_societe']
    except sqlite3.IntegrityError as exc:
        raise _refus_integrite(exc) from exc

def get_emprunt(id_emprunt):
    return fetchone('SELECT e.*, b.adresse_complete AS bien_libelle FROM emprunts e '
                    'LEFT JOIN biens b ON b.id_bien = e.id_bien WHERE e.id_emprunt=?', (id_emprunt,))

def lister_echeances(id_emprunt):
    return fetchall('SELECT * FROM emprunt_echeances WHERE id_emprunt=? ORDER BY date_echeance', (id_emprunt,))

def lister_emprunts(id_societe, id_bien=None):
    """Documentation retirée de la version publique."""
    requete = ('SELECT e.*, b.adresse_complete AS bien_libelle FROM emprunts e '
               'LEFT JOIN biens b ON b.id_bien = e.id_bien WHERE e.id_societe=?')
    params = [id_societe]
    if id_bien:
        requete += ' AND e.id_bien=?'
        params.append(id_bien)
    return fetchall(requete + ' ORDER BY e.libelle, e.id_emprunt', tuple(params))

def totaux_par_annee(echeances):
    """Documentation retirée de la version publique."""
    annees = {}
    for e in echeances:
        t = annees.setdefault(int(e['date_echeance'][:4]),
                              {'annee': int(e['date_echeance'][:4]), 'nb': 0, 'capital': 0, 'interets': 0,
                               'assurance': 0, 'deductible': 0})
        t['nb'] += 1
        t['capital'] += e['capital']
        t['interets'] += e['interets']
        t['assurance'] += e['assurance']
        t['deductible'] += e['interets'] + e['assurance']
    return [annees[a] for a in sorted(annees)]

def trous_probables(echeances):
    """Documentation retirée de la version publique."""
    if len(echeances) < 3:
        return []
    dates = [date.fromisoformat(e['date_echeance']) for e in echeances]
    intervalles = list(zip(dates, dates[1:]))[1:]
    ecarts = [(b - a).days for a, b in intervalles]
    mediane = statistics.median(ecarts)
    return [(a, b) for (a, b), ecart in zip(intervalles, ecarts) if ecart > RAPPORT_TROU * mediane]

def avertissements(emprunt, echeances):
    """Documentation retirée de la version publique."""
    avert, informations = [], []
    if not echeances:
        return avert, informations
    derniere = echeances[-1]
    paires = [(p, c) for p, c in zip(echeances, echeances[1:])
              if p['restant_du'] is not None and c['restant_du'] is not None]

    monte = any(c['restant_du'] > p['restant_du'] for p, c in paires)

    if derniere['restant_du'] is not None and derniere['restant_du'] > 0:
        avert.append({'code': 'W1', 'message': (
            f"Le tableau s'arrête au {date_fr(derniere['date_echeance'])} avec "
            f"{_euros(derniere['restant_du'])} restant dus : collez la suite "
            "(ou, si le prêt a été soldé, collez la ligne de solde : capital = restant dû, restant 0).")})

    if monte:
        informations.append("Tableau avec déblocages ou intérêts capitalisés : capital remboursé non contrôlé.")
    elif derniere['restant_du'] == 0:
        rembourse = sum(e['capital'] for e in echeances)
        if abs(rembourse - emprunt['capital_emprunte']) > TOLERANCE_CENTIMES * len(echeances):
            avert.append({'code': 'W2', 'message': (
                f"Capital remboursé {_euros(rembourse)} ≠ capital emprunté "
                f"{_euros(emprunt['capital_emprunte'])} : corrigez le capital emprunté ou le tableau "
                "(supprimez le tableau puis recollez-le).")})

    fautes = []
    for prec, cour in paires:
        if cour['capital'] == 0 and cour['restant_du'] > prec['restant_du']:
            continue
        if abs(prec['restant_du'] - cour['capital'] - cour['restant_du']) > TOLERANCE_CENTIMES:
            fautes.append(cour)
    for cour in fautes[:NB_AVERTISSEMENTS_MAX]:
        avert.append({'code': 'W3', 'message': (
            f"Échéance du {date_fr(cour['date_echeance'])} : le restant dû ne suit pas le capital remboursé. "
            "Supprimez le tableau et recollez-le.")})
    if len(fautes) > NB_AVERTISSEMENTS_MAX:
        avert.append({'code': 'W3', 'message': (
            f"… et {len(fautes) - NB_AVERTISSEMENTS_MAX} autre(s) échéance(s) dont le restant dû ne suit pas "
            "le capital remboursé.")})

    for a, b in trous_probables(echeances)[:NB_AVERTISSEMENTS_MAX]:
        avert.append({'code': 'W4', 'message': (
            f"Il manque probablement des échéances entre le {date_fr(a.isoformat())} et le "
            f"{date_fr(b.isoformat())} : collez-les.")})
    if derniere['restant_du'] is None:
        informations.append("Complétude non vérifiable : la dernière échéance n'a pas de restant dû.")
    return avert, informations

def etat_emprunt(emprunt, echeances):
    """Documentation retirée de la version publique."""
    avert, informations = avertissements(emprunt, echeances)
    if not echeances:
        etat, libelle = 'gris', 'Tableau vide'
    elif avert:
        etat, libelle = 'orange', f'{len(avert)} point(s) à vérifier'
    elif echeances[-1]['restant_du'] == 0:
        etat, libelle = 'vert', 'Complet et cohérent'
    else:
        etat, libelle = 'gris', 'Complétude non vérifiable'
    return {'etat': etat, 'libelle': libelle, 'avertissements': avert, 'informations': informations}
