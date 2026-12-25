"""Documentation retirée de la version publique."""
import re

_RAISE = re.compile(r"RAISE\s*\(\s*(?:ABORT|FAIL|ROLLBACK)\s*,\s*'((?:[^']|'')*)'\s*\)", re.IGNORECASE)

def messages_declencheurs(conn):
    """Documentation retirée de la version publique."""
    messages = set()
    for ligne in conn.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger'"):
        for texte in _RAISE.findall(ligne[0] or ''):
            messages.add(texte.replace("''", "'"))
    return messages

def message_declencheur(conn, exc):
    """Documentation retirée de la version publique."""
    texte = str(exc)
    return next((m for m in messages_declencheurs(conn) if m == texte), None)
