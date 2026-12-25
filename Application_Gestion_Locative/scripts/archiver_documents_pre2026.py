"""Documentation retirée de la version publique."""
from __future__ import annotations

import argparse
import csv
import os
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE_APP = os.path.abspath(os.path.join(ICI, os.pardir))
RACINE_PROJET = os.path.abspath(os.path.join(RACINE_APP, os.pardir))

DB_PAR_DEFAUT = os.path.join(RACINE_APP, 'données', 'gestion.db')
RAPPORT_PAR_DEFAUT = os.path.join(RACINE_PROJET, 'Imports',
                                  'Rapport_Archivage_Pre2026_2026-04-20.md')
JOURNAL_PAR_DEFAUT = os.path.join(RACINE_PROJET, 'Indexation', 'Journaux',
                                  'Archivage_Pre2026_2026-04-20.csv')

ANNEE_BASCULE = 2026

DUREE_VALIDITE_DPE_ANS = 10
CONFIRM_WRITE_ENV = "L1_CONFIRM_WRITE"

def _confirmer_ecriture_l1(dry_run: bool = False) -> bool:
    """Documentation retirée de la version publique."""
    if dry_run or os.environ.get(CONFIRM_WRITE_ENV) == "YES":
        return True
    print(
        "[L1-GUARD] Script write-capable bloque hors dry-run. "
        f"Relancer avec {CONFIRM_WRITE_ENV}=YES uniquement dans le contexte prevu.",
        file=sys.stderr,
    )
    return False

TYPES_KBIS = {'kbis', 'extrait_kbis', 'cni_associe'}
TYPES_STATUTS = {
    'statuts_sci', 'nouveaux_statuts_sci', 'statuts_sci_a_jour',
    'statuts_sci_modifies', 'projet_statuts_sci', 'statuts_societe',
}
TYPES_DPE = {'diagnostic_dpe', 'dpe', 'dpe_copropriete'}
TYPES_CONTRAT_PRET = {'contrat_pret', 'offre_pret'}
TYPES_ATTESTATION_PROPRIETE = {
    'attestation_propriete', 'attestation_notariale_achat',
}
TYPES_ACTE_ACQUISITION = {
    'acte_notarie_acquisition', 'acte_achat_notarie', 'acte_vente_notarie',
    'acte_notarie',
}
TYPES_LIASSE_FISCALE = {
    'liasse_fiscale_2072', 'liasse_fiscale_2065', 'bilan_comptable_sci',
}
TYPES_PV_AG = {'pv_ag_sci', 'pv_age_sci_achat_bien', 'pv_ag'}
TYPES_BAUX = {
    'bail', 'bail_nu', 'bail_meuble', 'bail_box', 'bail_box_parking',
    'bail_commercial', 'bail_commercial_ancien',
}

class ResultatAnalyse:
    """Documentation retirée de la version publique."""

    def __init__(self) -> None:
        self.a_archiver: list[dict] = []
        self.a_conserver: list[dict] = []
        self.deja_archives: list[dict] = []
        self.hors_scope: list[dict] = []
        self.stats = Counter()

def _resoudre_id_societe(cur: sqlite3.Cursor, doc: dict) -> str | None:
    """Documentation retirée de la version publique."""
    te = (doc.get('type_entite') or '').lower()
    ie = doc.get('id_entite') or ''
    idd = doc.get('id_document') or ''

    if ie:
        if te == 'societe':
            return ie
        if te == 'bien':
            row = cur.execute(
                "SELECT id_societe FROM biens WHERE id_bien = ?", (ie,)
            ).fetchone()
            if row and row[0]:
                return row[0]
        if te == 'locataire':
            row = cur.execute(
                """SELECT b.id_societe
                     FROM locataires l
                     JOIN biens b ON b.id_bien = l.id_bien_affecte
                    WHERE l.id_locataire = ?""",
                (ie,)
            ).fetchone()
            if row and row[0]:
                return row[0]
        if te in ('assurance', 'regularisation'):
            row = cur.execute(
                "SELECT id_societe FROM biens WHERE id_bien = ?", (ie,)
            ).fetchone()
            if row and row[0]:
                return row[0]

    if idd:
        row = cur.execute(
            """SELECT b.id_societe
                 FROM document_biens dbl
                 JOIN biens b ON b.id_bien = dbl.id_bien
                WHERE dbl.id_document = ?
                  AND b.id_societe IS NOT NULL
                ORDER BY dbl.id_bien
                LIMIT 1""",
            (idd,)
        ).fetchone()
        if row and row[0]:
            return row[0]

    return None

def _plus_recent(a: dict, b: dict) -> dict:
    """Documentation retirée de la version publique."""
    aa = a.get('annee_document')
    bb = b.get('annee_document')
    if aa is None and bb is None:
        return a
    if aa is None:
        return b
    if bb is None:
        return a
    if aa >= bb:
        return a
    return b

def analyser_documents(
    conn: sqlite3.Connection,
    annee_bascule: int = ANNEE_BASCULE,
) -> ResultatAnalyse:
    """Documentation retirée de la version publique."""
    resultat = ResultatAnalyse()
    cur = conn.cursor()

    cur.execute("""
        SELECT id_document, type_entite, id_entite, type_document,
               nom_fichier, annee_document, statut
          FROM documents
         WHERE (archive = 0 OR archive IS NULL)
         ORDER BY annee_document DESC NULLS LAST, id_document
    """)
    colonnes = [c[0] for c in cur.description]
    lignes = [dict(zip(colonnes, r)) for r in cur.fetchall()]

    annee_limite_dpe = annee_bascule - DUREE_VALIDITE_DPE_ANS

    dernier_kbis: dict[str, dict] = {}
    dernier_statuts: dict[str, dict] = {}
    dernier_liasse: dict[str, dict] = {}
    dernier_pv_ag: dict[str, dict] = {}

    id_societe_par_doc: dict[str, str | None] = {}
    for ligne in lignes:
        id_societe_par_doc[ligne['id_document']] = _resoudre_id_societe(cur, ligne)

    for ligne in lignes:
        annee = ligne.get('annee_document')
        if annee is None or annee >= annee_bascule:
            continue
        soc = id_societe_par_doc.get(ligne['id_document'])
        if not soc:
            continue
        tdoc = (ligne.get('type_document') or '').lower()
        if tdoc in TYPES_KBIS:
            cur_doc = dernier_kbis.get(soc)
            dernier_kbis[soc] = _plus_recent(cur_doc, ligne) if cur_doc else ligne
        if tdoc in TYPES_STATUTS:
            cur_doc = dernier_statuts.get(soc)
            dernier_statuts[soc] = _plus_recent(cur_doc, ligne) if cur_doc else ligne
        if tdoc in TYPES_LIASSE_FISCALE:
            cur_doc = dernier_liasse.get(soc)
            dernier_liasse[soc] = _plus_recent(cur_doc, ligne) if cur_doc else ligne
        if tdoc in TYPES_PV_AG:
            cur_doc = dernier_pv_ag.get(soc)
            dernier_pv_ag[soc] = _plus_recent(cur_doc, ligne) if cur_doc else ligne

    ids_dernier_kbis = {d['id_document'] for d in dernier_kbis.values()}
    ids_dernier_statuts = {d['id_document'] for d in dernier_statuts.values()}
    ids_dernier_liasse = {d['id_document'] for d in dernier_liasse.values()}
    ids_dernier_pv_ag = {d['id_document'] for d in dernier_pv_ag.values()}

    for ligne in lignes:
        statut = (ligne.get('statut') or '').strip()
        annee = ligne.get('annee_document')
        ligne['id_societe_resolu'] = id_societe_par_doc.get(ligne['id_document'])

        if statut == 'Archive':
            resultat.deja_archives.append(ligne)
            ligne['action'] = 'deja_archive'
            ligne['raison'] = 'idempotence'
            resultat.stats['deja_archive'] += 1
            continue

        if annee is None or annee >= annee_bascule:
            resultat.hors_scope.append(ligne)
            ligne['action'] = 'hors_scope'
            if annee is None:
                ligne['raison'] = 'annee_document_null'
                resultat.stats['hors_scope_annee_null'] += 1
            else:
                ligne['raison'] = f'annee >= {annee_bascule}'
                resultat.stats['hors_scope_post_bascule'] += 1
            continue

        tdoc = (ligne.get('type_document') or '').lower()
        idd = ligne['id_document']

        raison_conservation: str | None = None

        if tdoc in TYPES_KBIS and idd in ids_dernier_kbis:
            raison_conservation = 'dernier_kbis_par_societe'
        elif tdoc in TYPES_STATUTS and idd in ids_dernier_statuts:
            raison_conservation = 'dernier_statuts_par_societe'
        elif tdoc in TYPES_DPE and annee >= annee_limite_dpe:
            raison_conservation = f'dpe_valide_{annee}>= {annee_limite_dpe}'
        elif tdoc in TYPES_CONTRAT_PRET:
            raison_conservation = 'contrat_pret_potentiellement_actif'
        elif tdoc in TYPES_ATTESTATION_PROPRIETE:
            raison_conservation = 'attestation_propriete'
        elif tdoc in TYPES_ACTE_ACQUISITION:
            raison_conservation = 'acte_notarie_acquisition'
        elif tdoc in TYPES_LIASSE_FISCALE and idd in ids_dernier_liasse:
            raison_conservation = 'derniere_liasse_par_societe'
        elif tdoc in TYPES_PV_AG and idd in ids_dernier_pv_ag:
            raison_conservation = 'dernier_pv_ag_par_societe'
        elif tdoc in TYPES_BAUX:
            raison_conservation = 'bail_potentiellement_actif'

        if raison_conservation:
            ligne['action'] = 'conserve'
            ligne['raison'] = raison_conservation
            resultat.a_conserver.append(ligne)
            resultat.stats['conserve'] += 1
            resultat.stats[f'conserve_{raison_conservation}'] += 1
        else:
            ligne['action'] = 'archive'
            ligne['raison'] = f'pre_{annee_bascule}_type={tdoc or "inconnu"}'
            resultat.a_archiver.append(ligne)
            resultat.stats['archive'] += 1

    return resultat

def appliquer_archivage(conn: sqlite3.Connection,
                        ids_a_archiver: list[str]) -> int:
    """Documentation retirée de la version publique."""
    if not ids_a_archiver:
        return 0
    cur = conn.cursor()

    total = 0
    CHUNK = 500
    for i in range(0, len(ids_a_archiver), CHUNK):
        lot = ids_a_archiver[i:i + CHUNK]
        placeholders = ",".join("?" * len(lot))
        cur.execute(
            f"""UPDATE documents
                   SET statut = 'Archive'
                 WHERE id_document IN ({placeholders})
                   AND (statut IS NULL OR statut != 'Archive')""",
            lot,
        )
        total += cur.rowcount
    conn.commit()
    return total

def ecrire_journal_csv(chemin: str, resultat: ResultatAnalyse) -> None:
    """Documentation retirée de la version publique."""
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    maintenant = datetime.now().isoformat(timespec='seconds')
    colonnes = [
        'timestamp', 'id_document', 'type_document', 'annee_document',
        'action', 'raison', 'id_societe', 'type_entite', 'id_entite',
        'nom_fichier',
    ]
    toutes_lignes = (resultat.a_archiver + resultat.a_conserver
                     + resultat.deja_archives + resultat.hors_scope)
    with open(chemin, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=colonnes)
        writer.writeheader()
        for ligne in toutes_lignes:
            writer.writerow({
                'timestamp': maintenant,
                'id_document': ligne.get('id_document') or '',
                'type_document': ligne.get('type_document') or '',
                'annee_document': ligne.get('annee_document') or '',
                'action': ligne.get('action') or '',
                'raison': ligne.get('raison') or '',
                'id_societe': ligne.get('id_societe_resolu') or '',
                'type_entite': ligne.get('type_entite') or '',
                'id_entite': ligne.get('id_entite') or '',
                'nom_fichier': (ligne.get('nom_fichier') or '')[:200],
            })

def ecrire_rapport_markdown(chemin: str, resultat: ResultatAnalyse,
                             dry_run: bool, nb_updates: int,
                             md5_avant: str, md5_apres: str) -> None:
    """Documentation retirée de la version publique."""
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    total_examines = (len(resultat.a_archiver) + len(resultat.a_conserver)
                      + len(resultat.deja_archives) + len(resultat.hors_scope))

    tous_archives = resultat.a_archiver + resultat.deja_archives
    types_archives = Counter(
        (d.get('type_document') or 'inconnu') for d in tous_archives
    )
    types_conserves = Counter(
        (d.get('type_document') or 'inconnu') for d in resultat.a_conserver
    )
    societes_archives = Counter(
        (d.get('id_societe_resolu') or 'inconnu') for d in tous_archives
    )
    raisons_conservation = Counter(
        (d.get('raison') or 'inconnu') for d in resultat.a_conserver
    )

    top_anciens_conserves = sorted(
        resultat.a_conserver,
        key=lambda d: d.get('annee_document') or 9999,
    )[:10]

    lignes = [
        f"# Rapport d'archivage documents pre-{ANNEE_BASCULE}",
        "",
        f"- **Date d'execution** : {datetime.now().isoformat(timespec='seconds')}",
        f"- **Annee de bascule** : {ANNEE_BASCULE} (DEC-018)",
        f"- **Mode** : {'DRY-RUN (aucune modification BDD)' if dry_run else 'APPLIQUE (UPDATE effectue)'}",
        f"- **MD5 base avant** : `{md5_avant}`",
        f"- **MD5 base apres** : `{md5_apres}`",
        "",
        "## Synthese",
        "",
        f"- Total documents examines : **{total_examines}**",
        f"- Total documents en statut 'Archive' (nouveaux + anciens) : **{len(tous_archives)}**",
        f"  - Nouvellement archives ce run : **{len(resultat.a_archiver)}**",
        f"  - Deja archives par un run precedent : **{len(resultat.deja_archives)}**",
        f"- Documents conserves (regle de conservation) : **{len(resultat.a_conserver)}**",
        f"- Documents hors scope (annee >= {ANNEE_BASCULE} ou NULL) : **{len(resultat.hors_scope)}**",
        f"- UPDATE reellement effectues ce run : **{nb_updates}**",
        "",
        "## Repartition : archives par type_document (top 20)",
        "",
        "| Type | Nombre |",
        "|---|---:|",
    ]
    for t, n in types_archives.most_common(20):
        lignes.append(f"| `{t}` | {n} |")

    lignes += [
        "",
        "## Repartition : conserves par raison",
        "",
        "| Raison | Nombre |",
        "|---|---:|",
    ]
    for r, n in raisons_conservation.most_common():
        lignes.append(f"| `{r}` | {n} |")

    lignes += [
        "",
        "## Repartition : archives par societe (top 10)",
        "",
        "| id_societe | Nb archives |",
        "|---|---:|",
    ]
    for s, n in societes_archives.most_common(10):
        lignes.append(f"| `{s}` | {n} |")

    lignes += [
        "",
        "## Top 10 documents conserves les plus anciens",
        "",
        "| Annee | Type | Raison | id_document |",
        "|---:|---|---|---|",
    ]
    for d in top_anciens_conserves:
        lignes.append(
            f"| {d.get('annee_document') or '—'} | `{d.get('type_document') or '—'}` | "
            f"`{d.get('raison') or '—'}` | `{d.get('id_document')}` |"
        )

    lignes += [
        "",
        "## Details complets",
        "",
        f"Journal CSV exhaustif : `Indexation/Journaux/Archivage_Pre2026_2026-04-20.csv`",
        "",
        "Regles appliquees :",
        "",
        "1. Dernier K-bis par societe (kbis, extrait_kbis, cni_associe)",
        "2. Derniers statuts SCI par societe",
        f"3. DPE valide (annee >= {ANNEE_BASCULE - DUREE_VALIDITE_DPE_ANS})",
        "4. Tous les contrats de pret (potentiellement actifs)",
        "5. Toutes les attestations de propriete",
        "6. Tous les actes notaries d'acquisition",
        "7. Derniere liasse fiscale par societe",
        "8. Dernier PV AG par societe",
        "9. Tous les baux (potentiellement actifs)",
        "",
    ]

    with open(chemin, 'w', encoding='utf-8') as f:
        f.write("\n".join(lignes))

def md5_fichier(chemin: str) -> str:
    """Documentation retirée de la version publique."""
    import hashlib
    h = hashlib.md5()
    try:
        with open(chemin, 'rb') as f:
            for chunk in iter(lambda: f.read(65536), b''):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ''

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Archivage metier des documents pre-2026 (idempotent)"
    )
    parser.add_argument('--db', default=DB_PAR_DEFAUT,
                        help="Chemin SQLite (defaut : Application_Gestion_Locative/donnees/gestion.db)")
    parser.add_argument('--dry-run', action='store_true',
                        help="Analyse sans modification")
    parser.add_argument('--rapport', default=RAPPORT_PAR_DEFAUT,
                        help="Chemin du rapport markdown a ecrire")
    parser.add_argument('--journal', default=JOURNAL_PAR_DEFAUT,
                        help="Chemin du journal CSV exhaustif")
    args = parser.parse_args(argv)

    if not _confirmer_ecriture_l1(dry_run=args.dry_run):
        return 2

    if not os.path.isfile(args.db):
        print(f"[ERREUR] Base SQLite introuvable : {args.db}", file=sys.stderr)
        return 2

    md5_avant = md5_fichier(args.db)
    print(f"[INFO] Base : {args.db}")
    print(f"[INFO] MD5 avant : {md5_avant}")

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    try:
        resultat = analyser_documents(conn)
        print(f"[INFO] A archiver : {len(resultat.a_archiver)}")
        print(f"[INFO] A conserver : {len(resultat.a_conserver)}")
        print(f"[INFO] Hors scope : {len(resultat.hors_scope)}")
        print(f"[INFO] Deja archives : {len(resultat.deja_archives)}")

        if args.dry_run:
            nb_updates = 0
            print("[INFO] Mode dry-run : aucun UPDATE effectue.")
        else:
            ids = [d['id_document'] for d in resultat.a_archiver]
            nb_updates = appliquer_archivage(conn, ids)
            print(f"[INFO] UPDATE effectues : {nb_updates}")
    finally:
        conn.close()

    md5_apres = md5_fichier(args.db)
    print(f"[INFO] MD5 apres  : {md5_apres}")

    ecrire_journal_csv(args.journal, resultat)
    print(f"[OK] Journal CSV : {args.journal}")

    ecrire_rapport_markdown(args.rapport, resultat, args.dry_run,
                             nb_updates, md5_avant, md5_apres)
    print(f"[OK] Rapport : {args.rapport}")

    return 0

if __name__ == '__main__':
    raise SystemExit(main())
