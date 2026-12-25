"""Documentation retirée de la version publique."""
import json
import logging
import sqlite3

def preparer_reserve(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS journal_sorties_reserve (
        id_operation TEXT PRIMARY KEY, id_locataire TEXT NOT NULL,
        date_operation TEXT NOT NULL, faits TEXT NOT NULL, ip_source TEXT,
        id_journal INTEGER, date_recuperation TEXT, derniere_erreur TEXT)''')

def reserver_sortie(conn, id_operation, valeurs, locataire, ip_source):
    preparer_reserve(conn)
    faits = dict(valeurs, id_operation=id_operation,
                 statut_avant=locataire.get('statut_locataire'),
                 id_bien=locataire.get('id_bien_affecte'))
    conn.execute('''INSERT INTO journal_sorties_reserve
        (id_operation,id_locataire,date_operation,faits,ip_source)
        VALUES (?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'),?,?)''',
        (id_operation, valeurs['id_locataire'], json.dumps(faits, ensure_ascii=False), ip_source))

def recuperer_sortie(conn, id_operation):
    """Documentation retirée de la version publique."""
    preparer_reserve(conn)
    reserve = conn.execute('SELECT * FROM journal_sorties_reserve WHERE id_operation=?',
                           (id_operation,)).fetchone()
    if not reserve:
        return 'Trace historique non documentée : vérifier le journal fichier et les pièces de sortie. Aucun fait ancien n’a été reconstruit.'
    if reserve['id_journal'] is not None:
        return None
    conn.execute('SAVEPOINT recuperation_journal_sortie')
    try:
        detail = json.dumps({'date_operation': reserve['date_operation'],
                             'faits_origine': json.loads(reserve['faits'])}, ensure_ascii=False)
        cur = conn.execute('''INSERT INTO journal_audit
            (type_action,entite_type,entite_id,description,detail_apres,ip_source)
            VALUES ('sortie','locataire',?,?,?,?)''',
            (reserve['id_locataire'], 'Sortie enregistrée — opération ' + id_operation +
             ' du ' + reserve['date_operation'] + ' ; journal complété à la date de cette trace',
             detail, reserve['ip_source']))
        conn.execute('''UPDATE journal_sorties_reserve SET id_journal=?,
            date_recuperation=strftime('%Y-%m-%dT%H:%M:%fZ','now'),derniere_erreur=NULL
            WHERE id_operation=?''', (cur.lastrowid, id_operation))
        conn.execute('RELEASE recuperation_journal_sortie')
        return None
    except sqlite3.Error as exc:
        conn.execute('ROLLBACK TO recuperation_journal_sortie')
        conn.execute('RELEASE recuperation_journal_sortie')
        conn.execute('UPDATE journal_sorties_reserve SET derniere_erreur=? WHERE id_operation=?',
                     (str(exc), id_operation))
        logging.exception('Journal de sortie incomplet, faits réservés durablement : %s', id_operation)
        return 'Sortie conservée. Journalisation incomplète : les faits sont réservés durablement. Rouvrez ce bilan pour réessayer la journalisation, sans enregistrer une nouvelle sortie.'
