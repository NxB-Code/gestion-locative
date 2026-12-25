"""Documentation retirée de la version publique."""
from db.core import get_db_context

NATURE_HT, NATURE_TTC, NATURE_NON_SOUMIS = 'ht', 'ttc', 'non_soumis'
NATURES_LOYER_TVA = (NATURE_HT, NATURE_TTC, NATURE_NON_SOUMIS)
NATURE_A_RENSEIGNER = ''
_PREFIXE_CLE = 'tva_nature_loyer:'
LIBELLES_NATURE_LOYER = {'': 'à renseigner', 'ht': 'hors taxe', 'ttc': 'TVA comprise', 'non_soumis': 'non soumis à la TVA'}
OPTIONS_NATURE_LOYER = [('', 'À renseigner'), ('ht', "Hors taxe : la TVA s'ajoute au loyer saisi"),
                        ('ttc', 'TVA comprise dans le loyer saisi'), ('non_soumis', 'Loyer non soumis à la TVA')]
MSG_REFUS_NATURE = ("Loyers saisis pour la TVA : choisissez « hors taxe », « TVA comprise », « non soumis à la TVA » "
                    "ou « à renseigner ».")

def _cle(id_bien):
    return _PREFIXE_CLE + str(id_bien)

def nature_loyer_tva(id_bien, id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if not id_bien or not id_societe:
        return None
    sql = "SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?"
    params = (_cle(id_bien), str(id_societe))
    if conn is not None:
        ligne = conn.execute(sql, params).fetchone()
    else:
        with get_db_context() as ouverte:
            ligne = ouverte.execute(sql, params).fetchone()
    if not ligne:
        return None
    valeur = str(ligne[0] or '').strip().lower()
    return valeur if valeur in NATURES_LOYER_TVA else None

def nature_loyer_tva_brute(id_bien, id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if not id_bien or not id_societe:
        return None
    sql = "SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?"
    params = (_cle(id_bien), str(id_societe))
    if conn is not None:
        ligne = conn.execute(sql, params).fetchone()
    else:
        with get_db_context() as ouverte:
            ligne = ouverte.execute(sql, params).fetchone()
    if not ligne or ligne[0] is None:
        return None
    return str(ligne[0])

def nature_loyer_tva_hors_liste(id_bien, id_societe, conn=None):
    """Documentation retirée de la version publique."""
    brute = nature_loyer_tva_brute(id_bien, id_societe, conn)
    if brute is None or not brute.strip():
        return None
    return brute if nature_loyer_tva(id_bien, id_societe, conn) is None else None

def valider_nature_loyer_tva(valeur):
    """Documentation retirée de la version publique."""
    normalisee = str(valeur if valeur is not None else '').strip().lower()
    if normalisee != NATURE_A_RENSEIGNER and normalisee not in NATURES_LOYER_TVA:
        raise ValueError(MSG_REFUS_NATURE)
    return normalisee

def ecrire_nature_loyer_tva(id_bien, id_societe, valeur, conn=None):
    """Documentation retirée de la version publique."""
    if not id_bien or not str(id_bien).strip():
        raise ValueError("Bien à indiquer pour enregistrer la nature des loyers saisis.")
    if not id_societe or not str(id_societe).strip():
        raise ValueError("Société à indiquer pour enregistrer la nature des loyers saisis.")
    normalisee = valider_nature_loyer_tva(valeur)
    sql = "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)"
    params = (_cle(id_bien), normalisee, str(id_societe))
    if conn is not None:
        conn.execute(sql, params)
    else:
        with get_db_context(commit=True) as ouverte:
            ouverte.execute(sql, params)
    return normalisee
