"""Documentation retirée de la version publique."""
import sqlite3

def _lire(chemin, sql, params=()):
    conn = sqlite3.connect(str(chemin))
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()

def _ecrire(chemin, sql, params=()):
    conn = sqlite3.connect(str(chemin))
    conn.execute(sql, params)
    conn.commit()
    conn.close()

def _param(chemin, cle):
    lignes = _lire(chemin, "SELECT valeur FROM parametres WHERE cle = ? AND (id_societe IS NULL OR id_societe = '')",
                   (cle,))
    return lignes[0][0] if lignes else None

def _poser(chemin, cle, valeur):
    _ecrire(chemin, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')",
            (cle, str(valeur)))

def _texte(reponse):
    return reponse.get_data(as_text=True)
