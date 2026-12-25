"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
import subprocess
import threading
import time
from typing import Any

MODELE_FALLBACK_GEMMA = 'gemma4:e4b'

MODELES_PULL_AUTORISES: frozenset[str] = frozenset({
    'qwen3-vl:4b-instruct',
    'gemma4:e4b',
})

TIMEOUT_PULL_DEFAUT_S = 600

_POLL_INTERVAL_S = 0.5

class EtatBootstrap:
    """Documentation retirée de la version publique."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._etat: dict[str, Any] = {
            'statut': 'inconnu',
            'modele_actif': None,
            'modele_cible': None,
            'progression_pct': None,
            'message': None,
            'derniere_maj_ts': None,
        }

    def get(self) -> dict[str, Any]:
        """Documentation retirée de la version publique."""
        with self._lock:
            return dict(self._etat)

    def set(
        self,
        *,
        statut: str | None = None,
        modele_actif: str | None = None,
        modele_cible: str | None = None,
        progression_pct: int | None = None,
        message: str | None = None,
    ) -> None:
        """Documentation retirée de la version publique."""
        with self._lock:
            if statut is not None:
                self._etat['statut'] = statut
            if modele_actif is not None:
                self._etat['modele_actif'] = modele_actif
            if modele_cible is not None:
                self._etat['modele_cible'] = modele_cible
            if progression_pct is not None:
                self._etat['progression_pct'] = progression_pct
            if message is not None:
                self._etat['message'] = message
            self._etat['derniere_maj_ts'] = time.time()

    def reset(self) -> None:
        """Documentation retirée de la version publique."""
        with self._lock:
            self._etat = {
                'statut': 'inconnu',
                'modele_actif': None,
                'modele_cible': None,
                'progression_pct': None,
                'message': None,
                'derniere_maj_ts': None,
            }

_ETAT_GLOBAL = EtatBootstrap()

def get_etat_bootstrap() -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    return _ETAT_GLOBAL.get()

def reinitialiser_etat_bootstrap() -> None:
    """Documentation retirée de la version publique."""
    _ETAT_GLOBAL.reset()

def _lister_modeles_ollama(timeout: float = 2.0) -> list[str] | None:
    """Documentation retirée de la version publique."""
    try:
        from services.gemma_client import _detecter_ollama  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        logging.warning(
            "bootstrap_ollama: import _detecter_ollama impossible (%s)", exc,
        )
        return None
    try:
        return _detecter_ollama(timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        logging.warning("bootstrap_ollama: _detecter_ollama a leve (%s)", exc)
        return None

def _modele_est_present(modele_cible: str, modeles_dispos: list[str]) -> bool:
    """Documentation retirée de la version publique."""
    if not modele_cible or not modeles_dispos:
        return False
    cible_lower = modele_cible.lower().strip()
    cible_sans_latest = cible_lower.removesuffix(':latest')
    for m in modeles_dispos:
        m_low = m.lower().strip()
        if m_low == cible_lower:
            return True
        if m_low.removesuffix(':latest') == cible_sans_latest:
            return True
    return False

def _executer_ollama_pull(
    modele_cible: str,
    timeout_s: int,
) -> tuple[bool, str]:
    """Documentation retirée de la version publique."""
    cmd = ['ollama', 'pull', modele_cible]
    logging.info("bootstrap_ollama: lancement '%s'", ' '.join(cmd))
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except FileNotFoundError:
        return (False, "La commande 'ollama' n'est pas installee ou pas dans le PATH.")
    except OSError:

        logging.exception("bootstrap_ollama: lancement de 'ollama pull' impossible")
        return (False, "Impossible de lancer « ollama pull » : le détail est dans le journal")

    t0 = time.time()
    try:
        while True:
            if process.poll() is not None:
                break
            if time.time() - t0 > timeout_s:
                process.kill()
                return (False, f"Timeout depasse ({timeout_s}s).")
            ligne = process.stdout.readline() if process.stdout else ''
            if not ligne:
                time.sleep(_POLL_INTERVAL_S)
                continue
            ligne = ligne.strip()

            pct = _extraire_pourcentage(ligne)
            if pct is not None:
                _ETAT_GLOBAL.set(
                    statut='pulling',
                    modele_cible=modele_cible,
                    progression_pct=pct,
                    message=f"Telechargement {modele_cible} : {pct}%",
                )

        if process.stdout:
            for ligne in process.stdout.read().splitlines():
                logging.info("ollama pull: %s", ligne.strip())
    except Exception as exc:  # noqa: BLE001
        logging.warning("bootstrap_ollama: lecture stdout echec (%s)", exc)
    finally:
        try:
            if process.poll() is None:
                process.wait(timeout=5)
        except Exception:  # noqa: BLE001
            pass

    code_retour = process.returncode
    if code_retour == 0:
        return (True, '')
    return (
        False,
        f"'ollama pull' a echoue (code {code_retour}). "
        "Ollama est peut-etre eteint, le reseau coupe, ou le modele retire.",
    )

def _extraire_pourcentage(ligne: str) -> int | None:
    """Documentation retirée de la version publique."""
    import re  # noqa: PLC0415
    match = re.search(r'(\d{1,3})\s*%', ligne)
    if not match:
        return None
    try:
        val = int(match.group(1))
    except ValueError:
        return None
    if 0 <= val <= 100:
        return val
    return None

def verifier_modele_ou_pull(
    modele_cible: str,
    pull_si_absent: bool = True,
    timeout_pull_s: int = TIMEOUT_PULL_DEFAUT_S,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    if not modele_cible or not isinstance(modele_cible, str):
        return {
            'statut': 'echec',
            'modele': modele_cible,
            'raison': 'modele_cible vide ou invalide',
        }

    modeles = _lister_modeles_ollama()
    if modeles is None:
        return {
            'statut': 'echec',
            'modele': modele_cible,
            'raison': "Ollama n'est pas joignable sur 127.0.0.1:11434.",
        }

    if _modele_est_present(modele_cible, modeles):
        return {'statut': 'present', 'modele': modele_cible}

    if not pull_si_absent:
        return {
            'statut': 'echec',
            'modele': modele_cible,
            'raison': f"Modele {modele_cible} absent et pull_si_absent=False.",
        }

    if modele_cible not in MODELES_PULL_AUTORISES:
        return {
            'statut': 'echec',
            'modele': modele_cible,
            'raison': (
                f"Pull non autorise pour {modele_cible} (hors liste "
                f"MODELES_PULL_AUTORISES). Aucun telechargement automatique."
            ),
        }

    t0 = time.time()
    _ETAT_GLOBAL.set(
        statut='pulling',
        modele_cible=modele_cible,
        progression_pct=0,
        message=f"Telechargement {modele_cible} en cours...",
    )
    succes, raison = _executer_ollama_pull(modele_cible, timeout_pull_s)
    duree = time.time() - t0
    if not succes:
        return {
            'statut': 'echec',
            'modele': modele_cible,
            'raison': raison,
            'duree_s': duree,
        }
    return {
        'statut': 'pulled',
        'modele': modele_cible,
        'duree_s': duree,
    }

def _lire_modele_selectionne_safe() -> str:
    """Documentation retirée de la version publique."""
    try:
        from services.gemma_client import lire_modele_selectionne  # noqa: PLC0415
        valeur = lire_modele_selectionne()
        if not valeur or valeur == 'auto':
            return 'qwen3-vl:4b-instruct'
        return valeur
    except Exception as exc:  # noqa: BLE001
        logging.info(
            "bootstrap_ollama: lecture parametre echec (%s), fallback "
            "Qwen3-VL Instruct",
            exc,
        )
        return 'qwen3-vl:4b-instruct'

def bootstrap_modele_actif(
    timeout_pull_s: int = TIMEOUT_PULL_DEFAUT_S,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    modele_cible = _lire_modele_selectionne_safe()
    _ETAT_GLOBAL.set(
        statut='verification',
        modele_cible=modele_cible,
        message=f"Verification de la disponibilite de {modele_cible}...",
    )

    resultat_cible = verifier_modele_ou_pull(
        modele_cible,
        pull_si_absent=(modele_cible in MODELES_PULL_AUTORISES),
        timeout_pull_s=timeout_pull_s,
    )

    if resultat_cible.get('statut') in ('present', 'pulled'):
        _ETAT_GLOBAL.set(
            statut='present',
            modele_actif=modele_cible,
            progression_pct=100,
            message=f"Modele {modele_cible} operationnel.",
        )
        return {
            'statut': 'present',
            'modele_actif': modele_cible,
            'modele_cible': modele_cible,
            'message': f"Modele {modele_cible} operationnel.",
        }

    logging.warning(
        "bootstrap_ollama: cible %s indisponible (%s). Tentative fallback %s.",
        modele_cible,
        resultat_cible.get('raison'),
        MODELE_FALLBACK_GEMMA,
    )

    if modele_cible == MODELE_FALLBACK_GEMMA:
        raison = resultat_cible.get('raison') or "Raison inconnue."
        message = (
            f"Service IA indisponible : {MODELE_FALLBACK_GEMMA} echec "
            f"({raison}). Ouvrez Ollama ou verifiez votre connexion internet."
        )
        _ETAT_GLOBAL.set(statut='critique', message=message)
        return {
            'statut': 'critique',
            'modele_actif': None,
            'modele_cible': modele_cible,
            'message': message,
        }

    _ETAT_GLOBAL.set(
        statut='verification',
        message=(
            f"Modele {modele_cible} indisponible. "
            f"Bascule sur le fallback {MODELE_FALLBACK_GEMMA}..."
        ),
    )
    resultat_fb = verifier_modele_ou_pull(
        MODELE_FALLBACK_GEMMA,
        pull_si_absent=True,
        timeout_pull_s=timeout_pull_s,
    )
    if resultat_fb.get('statut') in ('present', 'pulled'):
        message = (
            f"Modele principal {modele_cible} indisponible — "
            f"mode degrade avec {MODELE_FALLBACK_GEMMA}."
        )
        _ETAT_GLOBAL.set(
            statut='fallback_gemma',
            modele_actif=MODELE_FALLBACK_GEMMA,
            progression_pct=100,
            message=message,
        )
        return {
            'statut': 'fallback_gemma',
            'modele_actif': MODELE_FALLBACK_GEMMA,
            'modele_cible': modele_cible,
            'message': message,
        }

    raison_fb = resultat_fb.get('raison') or "Raison inconnue."
    message = (
        "Service IA indisponible : ni le modele principal "
        f"({modele_cible}) ni le fallback ({MODELE_FALLBACK_GEMMA}) "
        f"ne sont utilisables ({raison_fb}). "
        "Ouvrez Ollama ou verifiez votre connexion internet."
    )
    _ETAT_GLOBAL.set(statut='critique', message=message)
    return {
        'statut': 'critique',
        'modele_actif': None,
        'modele_cible': modele_cible,
        'message': message,
    }

def demarrer_bootstrap_async(
    timeout_pull_s: int = TIMEOUT_PULL_DEFAUT_S,
) -> threading.Thread:
    """Documentation retirée de la version publique."""

    def _cible() -> None:
        try:
            bootstrap_modele_actif(timeout_pull_s=timeout_pull_s)
        except Exception as exc:  # noqa: BLE001 — defensif : jamais crash
            logging.exception(
                "bootstrap_ollama: exception non rattrapee dans le thread (%s)",
                exc,
            )

            _ETAT_GLOBAL.set(
                statut='critique',
                message="Bootstrap IA en erreur interne ; le détail est dans le journal.",
            )

    thread = threading.Thread(
        target=_cible,
        name='bootstrap_ollama',
        daemon=True,
    )
    thread.start()
    return thread
