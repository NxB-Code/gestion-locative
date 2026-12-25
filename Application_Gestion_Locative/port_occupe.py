"""Documentation retirée de la version publique."""
import os
import socket
import sys

CODE_OCCUPE = 3

def port_occupe(port):
    for adresse in ('127.0.0.1', '::1'):
        try:
            with socket.create_connection((adresse, port), timeout=0.5):
                return True
        except OSError:
            continue
    return False

if __name__ == '__main__':
    brut = (os.environ.get('GESTION_LOCATIVE_PORT') or '').strip()

    port = int(brut) if brut.isdigit() and int(brut) <= 65535 else 5000
    sys.exit(CODE_OCCUPE if port_occupe(port) else 0)
