"""Documentation retirée de la version publique."""
import re
from datetime import date, datetime, timedelta

from services.refus_metier import RefusMetier

MIGRATION_ID = '20261023_biens_prets_gratuits'


MIGRATION_ID_IR2 = '20261113_ir2_prets_gratuits_complements'

_FORME_ISO = re.compile(r'^\d{4}-\d{2}-\d{2}$')



USAGES_LOGEMENT = ('habitation_nu', 'habitation_meuble', '')

USAGES_NON_DEPENDANCE = ('commercial', 'professionnel')


def usage_est_logement(usage):
    """Documentation retirée de la version publique."""
    return (usage or '').strip() in USAGES_LOGEMENT



MESSAGE_LOGEMENT_PAS_DEPENDANCE = ("Un logement n'est pas une dépendance : laissez le champ « dépendance du logement » vide "
                                   "pour ce bien.")


class PretInvalide(RefusMetier):
    """Documentation retirée de la version publique."""




def migrer_biens_prets_gratuits(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS biens_prets_gratuits (
            id_pret      INTEGER PRIMARY KEY AUTOINCREMENT,
            id_bien      TEXT NOT NULL REFERENCES biens(id_bien) ON UPDATE CASCADE,
            date_debut   TEXT NOT NULL,
            date_fin     TEXT DEFAULT '',
            occupant     TEXT NOT NULL DEFAULT '',
            id_associe   TEXT NULL,
            notes        TEXT DEFAULT '',
            date_saisie  TEXT DEFAULT '',
            archive      INTEGER DEFAULT 0,
            date_archive TEXT DEFAULT ''
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_biens_prets_gratuits_bien "
        "ON biens_prets_gratuits(id_bien, archive)")


def migrer_ir2_prets_gratuits_complements(conn):
    """Documentation retirée de la version publique."""
    colonnes = {ligne[1] for ligne in conn.execute("PRAGMA table_info(biens_prets_gratuits)").fetchall()}
    if 'dates_a_confirmer' not in colonnes:
        conn.execute(
            "ALTER TABLE biens_prets_gratuits ADD COLUMN dates_a_confirmer INTEGER NOT NULL DEFAULT 0 "
            "CHECK (typeof(dates_a_confirmer) = 'integer' AND dates_a_confirmer IN (0, 1))")
    if 'id_bien_logement' not in colonnes:
        conn.execute(
            "ALTER TABLE biens_prets_gratuits ADD COLUMN id_bien_logement TEXT NULL REFERENCES biens(id_bien) "
            "CHECK (id_bien_logement IS NULL OR id_bien_logement <> id_bien)")




def _date_iso(texte):
    """Documentation retirée de la version publique."""
    brut = str(texte if texte is not None else '').strip()
    if not _FORME_ISO.match(brut):
        return None
    try:
        return date.fromisoformat(brut)
    except ValueError:
        return None


def _jjmmaaaa(d):
    return d.strftime('%d/%m/%Y')


def _fin_ou_none(texte):
    """Documentation retirée de la version publique."""
    brut = str(texte if texte is not None else '').strip()
    return _date_iso(brut) if brut else None


def intervalle_dans_annee(periode, annee):
    """Documentation retirée de la version publique."""
    debut_an, fin_an = date(int(annee), 1, 1), date(int(annee), 12, 31)
    d_debut = _date_iso(periode['date_debut'])
    d_fin = _fin_ou_none(periode['date_fin'])
    if d_debut is None or (periode['date_fin'] and d_fin is None):
        return None
    intervalle = (max(d_debut, debut_an), min(d_fin, fin_an) if d_fin else fin_an)
    return intervalle if intervalle[0] <= intervalle[1] else None


def fusionner_intervalles(intervalles):
    """Documentation retirée de la version publique."""
    fusion = []
    for d_debut, d_fin in sorted(intervalles):
        if fusion and d_debut <= fusion[-1][1] + timedelta(days=1):
            fusion[-1][1] = max(fusion[-1][1], d_fin)
        else:
            fusion.append([d_debut, d_fin])
    return fusion


def intervalles_de_l_annee(periodes, annee):
    """Documentation retirée de la version publique."""
    return fusionner_intervalles(i for i in (intervalle_dans_annee(p, annee) for p in periodes) if i is not None)


def borne_dans_annee(periode, annee):
    """Documentation retirée de la version publique."""
    debut_an, fin_an = date(int(annee), 1, 1), date(int(annee), 12, 31)
    for texte in (periode['date_debut'], periode['date_fin']):
        d = _date_iso(texte) if str(texte or '').strip() else None
        if d is not None and debut_an <= d <= fin_an:
            return True
    return False




def lire_prets_gratuits(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    debut_an, fin_an = date(annee, 1, 1), date(annee, 12, 31)
    jours_annee = (fin_an - debut_an).days + 1
    lignes = conn.execute(
        "SELECT p.id_pret, p.id_bien, p.date_debut, COALESCE(p.date_fin, '') AS date_fin, "
        "       COALESCE(p.occupant, '') AS occupant, p.id_associe, COALESCE(p.notes, '') AS notes, "
        "       p.dates_a_confirmer, p.id_bien_logement "
        "FROM biens_prets_gratuits p JOIN biens b ON b.id_bien = p.id_bien "
        "WHERE b.id_societe = ? AND COALESCE(p.archive, 0) = 0 "
        "  AND p.date_debut <= ? AND (COALESCE(p.date_fin, '') = '' OR p.date_fin >= ?) "
        "ORDER BY p.id_bien, p.date_debut, p.id_pret",
        (id_societe, fin_an.isoformat(), debut_an.isoformat())).fetchall()

    par_bien = {}
    for l in lignes:
        id_pret, id_bien, d_debut, d_fin, occupant, id_associe, notes, a_confirmer, logement = (l[i] for i in range(9))
        par_bien.setdefault(id_bien, []).append({
            'id_pret': id_pret, 'date_debut': d_debut, 'date_fin': d_fin,
            'occupant': occupant, 'id_associe': id_associe, 'notes': notes,
            'dates_a_confirmer': int(a_confirmer or 0), 'id_bien_logement': logement})

    resultat = {}
    for id_bien, periodes in par_bien.items():
        fusion = intervalles_de_l_annee(periodes, annee)
        jours = sum((f[1] - f[0]).days + 1 for f in fusion)
        if jours == 0:
            continue
        dernier = periodes[-1]
        resultat[id_bien] = {
            'jours': jours,
            'jours_annee': jours_annee,
            'annee_entiere': jours == jours_annee,
            'occupant': dernier['occupant'],
            'id_associe': dernier['id_associe'],
            'periodes': periodes,
            'dates_a_confirmer': any(p['dates_a_confirmer'] for p in periodes),
        }
    return resultat




def _lire_fin(date_fin, d_debut):
    """Documentation retirée de la version publique."""
    brut_fin = str(date_fin if date_fin is not None else '').strip()
    if not brut_fin:
        return None
    d_fin = _date_iso(brut_fin)
    if d_fin is None:
        raise PretInvalide(
            f"La date de fin « {brut_fin} » n'est pas une date valide : saisissez un jour réel, "
            "ou laissez le champ vide si le prêt est en cours.")
    if d_fin < d_debut:
        raise PretInvalide(
            f"La date de fin ({_jjmmaaaa(d_fin)}) précède la date de début ({_jjmmaaaa(d_debut)}) : "
            "corrigez l'une des deux dates, ou laissez la fin vide si le prêt est en cours.")
    return d_fin


def _verifier_chevauchement(conn, id_bien, d_debut, d_fin, sauf=None):
    """Documentation retirée de la version publique."""


    fin_nouvelle = d_fin.isoformat() if d_fin else ''
    existante = conn.execute(
        "SELECT date_debut, COALESCE(date_fin, '') FROM biens_prets_gratuits "
        "WHERE id_bien = ? AND COALESCE(archive, 0) = 0 AND id_pret IS NOT ? "
        "  AND (COALESCE(date_fin, '') = '' OR date_fin >= ?) AND (? = '' OR date_debut <= ?) "
        "ORDER BY date_debut LIMIT 1",
        (id_bien, sauf, d_debut.isoformat(), fin_nouvelle, fin_nouvelle)).fetchone()
    if existante:
        e_debut, e_fin = _date_iso(existante[0]), _fin_ou_none(existante[1])
        texte_existante = (f"du {_jjmmaaaa(e_debut)} au {_jjmmaaaa(e_fin)}" if e_fin
                           else f"depuis le {_jjmmaaaa(e_debut)} (en cours)") if e_debut else "déjà saisie"
        raise PretInvalide(
            f"Cette période en chevauche une déjà déclarée pour ce bien ({texte_existante}) : "
            "retirez l'ancienne période ou modifiez les dates (le jour de fin d'une période "
            "ne peut pas être le jour de début de la suivante).")


def changer_fin_pret(conn, id_pret, date_fin, attendu):
    """Documentation retirée de la version publique."""
    ligne = conn.execute(
        "SELECT id_bien, date_debut, COALESCE(date_fin, '') FROM biens_prets_gratuits "
        "WHERE id_pret = ? AND COALESCE(archive, 0) = 0", (id_pret,)).fetchone()
    if not ligne:
        raise PretInvalide("Cette période n'existe pas (ou elle est déjà retirée).")
    id_bien, debut, ancienne = ligne[0], ligne[1], ligne[2]
    if str(attendu if attendu is not None else '') != ancienne:
        raise PretInvalide("Cette page est périmée : la fin de cette période a changé depuis son affichage. "
                           "Rechargez la fiche du bien.")
    d_debut = _date_iso(debut)
    if d_debut is None:
        raise PretInvalide("La date de début de cette période est illisible : retirez-la, puis déclarez-la de nouveau.")
    d_fin = _lire_fin(date_fin, d_debut)
    nouvelle = d_fin.isoformat() if d_fin else ''
    if nouvelle == ancienne:
        raise PretInvalide("La fin de cette période est déjà celle-là : rien à changer.")
    _verifier_chevauchement(conn, id_bien, d_debut, d_fin, sauf=id_pret)
    conn.execute("UPDATE biens_prets_gratuits SET date_fin = ? WHERE id_pret = ?", (nouvelle, id_pret))
    return id_bien, ancienne, nouvelle


def enregistrer_pret(conn, id_bien, date_debut, date_fin, occupant, id_associe=None, notes='',
                     id_bien_logement=None, dates_a_confirmer=0):
    """Documentation retirée de la version publique."""
    brut_debut = str(date_debut if date_debut is not None else '').strip()
    d_debut = _date_iso(brut_debut)
    if d_debut is None:
        raise PretInvalide(
            f"La date de début « {brut_debut} » n'est pas une date valide : saisissez un jour réel "
            "(par exemple 01/03/2020).")
    d_fin = _lire_fin(date_fin, d_debut)
    occupant = str(occupant if occupant is not None else '').strip()
    if not occupant:
        raise PretInvalide("L'occupant est obligatoire : indiquez qui occupe le bien gratuitement.")

    if dates_a_confirmer not in (0, 1):
        raise PretInvalide("Le marquage « dates à confirmer » est coché ou non : rechargez la fiche du bien.")
    dates_a_confirmer = int(dates_a_confirmer)

    bien = conn.execute(
        "SELECT id_societe, COALESCE(archive, 0), usage_bien FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    if not bien:
        raise PretInvalide("Ce bien n'existe pas : choisissez un bien de votre patrimoine.")
    if bien[1]:
        raise PretInvalide("Ce bien est archivé : désarchivez-le avant de déclarer un prêt gratuit.")
    id_societe = bien[0]
    id_bien_logement = str(id_bien_logement).strip() if id_bien_logement is not None else ''
    if id_bien_logement:
        _verifier_lien_de_dependance(conn, id_bien, bien[2], id_societe, id_bien_logement)

    _verifier_chevauchement(conn, id_bien, d_debut, d_fin)

    id_associe = str(id_associe).strip() if id_associe is not None else ''
    if id_associe:
        associe = conn.execute(
            "SELECT 1 FROM associes WHERE id_associe = ? AND id_societe = ?", (id_associe, id_societe)).fetchone()
        if not associe:
            raise PretInvalide(
                "Cet associé n'appartient pas à la société de ce bien : choisissez un associé de la société, "
                "ou laissez le champ vide si l'occupant n'est pas associé.")

    curseur = conn.execute(
        "INSERT INTO biens_prets_gratuits (id_bien, date_debut, date_fin, occupant, id_associe, notes, "
        "date_saisie, archive, date_archive, dates_a_confirmer, id_bien_logement) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 0, '', ?, ?)",
        (id_bien, d_debut.isoformat(), d_fin.isoformat() if d_fin else '', occupant, id_associe or None,
         str(notes if notes is not None else '').strip(), datetime.now().isoformat(timespec='seconds'),
         dates_a_confirmer, id_bien_logement or None))
    return curseur.lastrowid


def _verifier_lien_de_dependance(conn, id_bien, usage_du_bien, id_societe, id_bien_logement):
    """Documentation retirée de la version publique."""
    if id_bien_logement == id_bien:
        raise PretInvalide("Un bien ne peut pas être sa propre dépendance : choisissez le logement dont il dépend, "
                           "ou laissez le champ vide.")
    logement = conn.execute(
        "SELECT id_societe, COALESCE(archive, 0), usage_bien FROM biens WHERE id_bien = ?",
        (id_bien_logement,)).fetchone()
    if not logement:
        raise PretInvalide("Le logement indiqué n'existe pas : choisissez un logement de votre patrimoine, "
                           "ou laissez le champ vide si ce bien n'est pas une dépendance.")
    if logement[1]:
        raise PretInvalide("Le logement indiqué est archivé : désarchivez-le ou choisissez un autre logement, "
                           "ou laissez le champ vide.")
    if logement[0] != id_societe:
        raise PretInvalide("Le logement indiqué n'appartient pas à la société de ce bien : choisissez un logement "
                           "de la même société, ou laissez le champ vide.")
    if not usage_est_logement(logement[2]):
        raise PretInvalide("Le bien indiqué n'est pas un logement : choisissez le logement dont ce bien est la "
                           "dépendance, ou laissez le champ vide.")
    if (usage_du_bien or '').strip() in USAGES_NON_DEPENDANCE:
        raise PretInvalide("Un local commercial ou professionnel n'est pas une dépendance d'un logement (BOFiP § 20) : "
                           "déclarez-le sans logement, sa valeur locative est imposable.")
    if usage_est_logement(usage_du_bien):
        raise PretInvalide(MESSAGE_LOGEMENT_PAS_DEPENDANCE)


def basculer_dates_a_confirmer(conn, id_pret, valeur, attendu):
    """Documentation retirée de la version publique."""
    for nom, v in (('valeur', valeur), ('attendu', attendu)):
        if v not in (0, 1):
            raise PretInvalide(f"L'état « dates à confirmer » ({nom}) doit être 0 ou 1 : rechargez la fiche du bien.")
    ligne = conn.execute(
        "SELECT id_bien, dates_a_confirmer FROM biens_prets_gratuits WHERE id_pret = ? AND COALESCE(archive, 0) = 0",
        (id_pret,)).fetchone()
    if not ligne:
        raise PretInvalide("Cette période n'existe pas (ou elle est déjà retirée).")
    if int(ligne[1]) != int(attendu):
        raise PretInvalide("Cette page est périmée : l'état des dates de cette période a changé depuis son affichage. "
                           "Rechargez la fiche du bien.")
    if int(valeur) == int(ligne[1]):
        raise PretInvalide("Les dates de cette période sont déjà dans cet état : rien à changer.")
    conn.execute("UPDATE biens_prets_gratuits SET dates_a_confirmer = ? WHERE id_pret = ?", (int(valeur), id_pret))
    return ligne[0]


def retirer_pret(conn, id_pret):
    """Documentation retirée de la version publique."""
    ligne = conn.execute(
        "SELECT id_bien FROM biens_prets_gratuits WHERE id_pret = ? AND COALESCE(archive, 0) = 0",
        (id_pret,)).fetchone()
    if not ligne:
        raise PretInvalide("Cette période n'existe pas (ou elle est déjà retirée).")
    conn.execute(
        "UPDATE biens_prets_gratuits SET archive = 1, date_archive = ? WHERE id_pret = ?",
        (datetime.now().isoformat(timespec='seconds'), id_pret))
    return ligne[0]




def lister_prets_du_bien(conn, id_bien):
    """Documentation retirée de la version publique."""
    lignes = conn.execute(
        "SELECT p.id_pret, p.date_debut, COALESCE(p.date_fin, '') AS date_fin, COALESCE(p.occupant, '') AS occupant, "
        "       p.id_associe, COALESCE(a.nom_complet, '') AS nom_associe, p.dates_a_confirmer, p.id_bien_logement, "
        "       COALESCE(l.adresse_complete, '') AS adresse_logement "
        "FROM biens_prets_gratuits p LEFT JOIN associes a ON a.id_associe = p.id_associe "
        "     LEFT JOIN biens l ON l.id_bien = p.id_bien_logement "
        "WHERE p.id_bien = ? AND COALESCE(p.archive, 0) = 0 "
        "ORDER BY p.date_debut DESC, p.id_pret DESC", (id_bien,)).fetchall()
    return [{'id_pret': l[0], 'date_debut': l[1], 'date_fin': l[2], 'occupant': l[3],
             'id_associe': l[4], 'nom_associe': l[5], 'dates_a_confirmer': int(l[6] or 0),
             'id_bien_logement': l[7], 'adresse_logement': l[8]} for l in lignes]


def pret_couvrant(periodes, jour):
    """Documentation retirée de la version publique."""
    iso = jour.isoformat()
    for p in periodes or []:
        if p['date_debut'] <= iso and (not p['date_fin'] or p['date_fin'] >= iso):
            return p
    return None
