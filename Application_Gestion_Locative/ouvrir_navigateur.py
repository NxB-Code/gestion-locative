"""Documentation retirée de la version publique."""
import threading
import time
import webbrowser

from port_occupe import port_occupe

DELAI_MAXIMAL = 120
PAUSE = 0.5

def attendre_puis_ouvrir(port):
    """Documentation retirée de la version publique."""
    limite = time.monotonic() + DELAI_MAXIMAL
    while time.monotonic() < limite:
        if port_occupe(port):
            webbrowser.open(f'http://localhost:{port}')
            return
        time.sleep(PAUSE)

def ouvrir_quand_pret(port):
    fil = threading.Thread(target=attendre_puis_ouvrir, args=(port,), daemon=True)
    fil.start()
    return fil
