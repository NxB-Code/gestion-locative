"""Migration douce : `documents_locataire` (legacy) -> `documents` + N-N.

Mission P5 Fusion widgets documents fiche locataire (2026-04-26, option b
audit). Le widget historique « par categorie » de la fiche locataire ecrivait
ses uploads dans une table dediee `documents_locataire` (singulier). La fusion
des 3 zones documentaires de la fiche locataire en un volet unique niveau 3
implique de migrer ces lignes vers la table canonique `documents` (modele
DEC-022/023) avec une liaison N-N `document_locataires`.

Le script :
  1. Prend un backup horodate de la base avant toute mutation (sauf
     re-execution detectee comme deja-migree).
  2. Lit toutes les lignes non archivees de `documents_locataire`.
  3. Pour chacune, verifie si une ligne `documents` equivalente existe deja
     (heuristique : meme `nom_fichier` + locataire deja lie en N-N). Si oui,
     skip (idempotent).
  4. Sinon : INSERT dans `documents` (id genere) + INSERT dans
     `document_locataires`, puis DELETE de la ligne `documents_locataire`.
  5. Journalise chaque action et affiche un resume final.

Mode dry-run : passer `--dry-run` pour auditer sans muter la base.

Usage :
    python -m scripts.migrer_documents_locataire_legacy [--dry-run] [--db CHEMIN]
"""

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
import uuid
from datetime import datetime

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from db.documents import mapper_categorie_locataire_vers_type_document  # noqa: E402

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

def _resoudre_chemin_db(arg_db: str | None) -> str:
    """Documentation retirée de la version publique."""
    if arg_db:
        return arg_db

    from db.core import DB_PATH  # noqa: WPS433
    return DB_PATH

def _backup_db(db_path: str) -> str:
    """Documentation retirée de la version publique."""
    racine_projet = os.path.dirname(os.path.dirname(os.path.abspath(_BASE_DIR)))

    candidat = os.path.join(racine_projet, 'Backups')
    if not os.path.isdir(candidat):
        candidat = os.path.join(_BASE_DIR, 'données', 'backups')
        os.makedirs(candidat, exist_ok=True)
    nom = f"gestion_avant_fusion_widgets_documents_{datetime.now():%Y-%m-%d_%H%M%S}.db"
    dest = os.path.join(candidat, nom)
    shutil.copy2(db_path, dest)
    return dest

def _doc_deja_migre(conn: sqlite3.Connection, id_locataire: str, nom_fichier: str) -> bool:
    """Documentation retirée de la version publique."""
    row = conn.execute(
        """
        SELECT 1
          FROM documents d
          JOIN document_locataires dl ON dl.id_document = d.id_document
         WHERE dl.id_locataire = ?
           AND d.nom_fichier   = ?
         LIMIT 1
        """,
        (id_locataire, nom_fichier),
    ).fetchone()
    return row is not None

def _generer_id_document_unique(conn: sqlite3.Connection) -> str:
    """Documentation retirée de la version publique."""
    while True:
        candidat = 'DOC-' + uuid.uuid4().hex[:12]
        existe = conn.execute(
            "SELECT 1 FROM documents WHERE id_document = ?",
            (candidat,),
        ).fetchone()
        if not existe:
            return candidat

def migrer(db_path: str, dry_run: bool = False) -> dict:
    """Documentation retirée de la version publique."""
    resume = {
        'lus': 0, 'skip': 0, 'inseres': 0, 'lies': 0,
        'supprimes': 0, 'backup': None, 'details': [],
    }

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """SELECT id_document, id_locataire, categorie, nom_fichier,
                      chemin_fichier, date_ajout, notes, archive
                 FROM documents_locataire
                WHERE archive = 0
                ORDER BY id_document"""
        ).fetchall()
        resume['lus'] = len(rows)
        if not rows:
            return resume

        a_migrer = []
        for row in rows:
            if _doc_deja_migre(conn, row['id_locataire'], row['nom_fichier']):
                resume['skip'] += 1
                resume['details'].append({
                    'action': 'skip',
                    'raison': 'deja-migre',
                    'id_legacy': row['id_document'],
                    'id_locataire': row['id_locataire'],
                    'nom_fichier': row['nom_fichier'],
                })
            else:
                a_migrer.append(row)

        if not a_migrer:
            return resume

        if not dry_run:
            resume['backup'] = _backup_db(db_path)

        for row in a_migrer:
            type_document, note_categorie = mapper_categorie_locataire_vers_type_document(
                row['categorie']
            )
            id_doc = _generer_id_document_unique(conn)
            date_indexation = datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
            date_emission = (row['date_ajout'] or '')[:10]
            chemin_relatif = row['chemin_fichier'] or ''
            chemin_absolu = ''
            if chemin_relatif:
                upload_dir = os.path.join(_BASE_DIR, 'uploads')
                chemin_absolu = os.path.join(upload_dir, chemin_relatif)

            notes_finales = (row['notes'] or '').strip()
            if note_categorie:
                if notes_finales:
                    notes_finales = f"{notes_finales} | {note_categorie}"
                else:
                    notes_finales = note_categorie

            details = {
                'action': 'migrer',
                'id_legacy': row['id_document'],
                'id_locataire': row['id_locataire'],
                'categorie': row['categorie'],
                'nom_fichier': row['nom_fichier'],
                'id_document_nouveau': id_doc,
                'type_document': type_document,
            }

            if dry_run:
                details['action'] = 'dry-run'
                resume['details'].append(details)
                continue

            try:
                with conn:
                    conn.execute(
                        """INSERT INTO documents (
                                id_document, type_entite, id_entite, type_document,
                                nom_fichier, date_emission, date_expiration, statut,
                                notes, chemin_fichier, nom_affiche,
                                chemin_fichier_absolu, hash_md5, niveau_exploitation,
                                ocr_texte_integral, score_classification,
                                type_document_sous_type, annee_document, montant_cents,
                                numero_piece, date_indexation, archive
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                        (
                            id_doc, '', '', type_document,
                            row['nom_fichier'], date_emission, '', 'Valide',
                            notes_finales, chemin_relatif, row['nom_fichier'],
                            chemin_absolu, '', 'A',
                            '', None,
                            '', None, None,
                            '', date_indexation,
                        ),
                    )
                    resume['inseres'] += 1

                    conn.execute(
                        """INSERT OR IGNORE INTO document_locataires (id_document, id_locataire)
                               VALUES (?, ?)""",
                        (id_doc, row['id_locataire']),
                    )
                    resume['lies'] += 1

                    conn.execute(
                        "DELETE FROM documents_locataire WHERE id_document = ?",
                        (row['id_document'],),
                    )
                    resume['supprimes'] += 1

                resume['details'].append(details)
            except Exception as exc:  # noqa: BLE001
                details['action'] = 'erreur'
                details['erreur'] = str(exc)
                resume['details'].append(details)
    finally:
        conn.close()
    return resume

def _imprimer_resume(resume: dict) -> None:
    print('--- Migration documents_locataire -> documents (N-N) ---')
    print(f"  Lues       : {resume['lus']}")
    print(f"  Deja-migre : {resume['skip']}")
    print(f"  INSERT documents       : {resume['inseres']}")
    print(f"  INSERT document_locataires : {resume['lies']}")
    print(f"  DELETE documents_locataire : {resume['supprimes']}")
    if resume['backup']:
        print(f"  Backup     : {resume['backup']}")
    print('  Detail :')
    for d in resume['details']:
        print('   -', d)

def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true',
                        help='Audite sans muter la base.')
    parser.add_argument('--db', default=None,
                        help='Chemin de la base (defaut : DB_PATH).')
    args = parser.parse_args()
    if not _confirmer_ecriture_l1(dry_run=args.dry_run):
        sys.exit(2)
    db_path = _resoudre_chemin_db(args.db)
    print(f"Base ciblee : {db_path}")
    if not os.path.exists(db_path):
        print(f"ERREUR : base introuvable ({db_path})")
        sys.exit(2)
    resume = migrer(db_path, dry_run=args.dry_run)
    _imprimer_resume(resume)

if __name__ == '__main__':
    _main()
