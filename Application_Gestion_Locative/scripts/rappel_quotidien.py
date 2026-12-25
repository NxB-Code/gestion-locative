"""Documentation retirée de la version publique."""
import argparse
import logging
import os
import sys

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
_log = logging.getLogger('rappel_quotidien')

SEVERITES_RAPPEL = ('critique', 'avertissement')

def selectionner_alertes(toutes_alertes):
    """Documentation retirée de la version publique."""
    retenues = [a for a in toutes_alertes
                if a.get('severite') in SEVERITES_RAPPEL]
    ordre = {'critique': 0, 'avertissement': 1}
    retenues.sort(key=lambda a: (ordre.get(a.get('severite'), 9),
                                 a.get('categorie', ''),
                                 a.get('message', '')))
    return retenues

def construire_message(alertes, date_str):
    """Documentation retirée de la version publique."""
    nb_crit = sum(1 for a in alertes if a.get('severite') == 'critique')
    nb_avert = len(alertes) - nb_crit
    sujet = (f"Gestion locative — {nb_crit} alerte(s) critique(s), "
             f"{nb_avert} avertissement(s) — {date_str}")

    lignes = [f"Rappel quotidien du {date_str}", ""]
    if nb_crit:
        lignes.append(f"== {nb_crit} ALERTE(S) CRITIQUE(S) ==")
        for a in (x for x in alertes if x.get('severite') == 'critique'):
            cat = a.get('categorie', '')
            lignes.append(f"  - [{cat}] {a.get('message', '')}")
        lignes.append("")
    if nb_avert:
        lignes.append(f"== {nb_avert} AVERTISSEMENT(S) ==")
        for a in (x for x in alertes if x.get('severite') == 'avertissement'):
            cat = a.get('categorie', '')
            lignes.append(f"  - [{cat}] {a.get('message', '')}")
        lignes.append("")
    lignes.append("Ouvrez l'application pour le détail et les actions.")
    return sujet, "\n".join(lignes)

def _resoudre_destinataire(smtp, get_parametre):
    return (
        (get_parametre('rappel_quotidien_dest', '') or '').strip()
        or (smtp.get('alertes_bail_dest') or '').strip()
        or (smtp.get('smtp_from') or '').strip()
        or (smtp.get('smtp_user') or '').strip()
    )

def envoyer_rappel(dry_run=False):
    """Documentation retirée de la version publique."""
    from datetime import date
    from database import get_toutes_alertes, get_parametres_smtp, get_parametre

    date_str = date.today().strftime('%d/%m/%Y')

    alertes = selectionner_alertes(get_toutes_alertes(pour_envoi=True))

    if not alertes:
        _log.info("Aucune alerte critique/avertissement — pas d'email.")
        return {'statut': 'rien_a_signaler', 'nb_alertes': 0}

    sujet, corps = construire_message(alertes, date_str)

    if dry_run:
        _log.info("DRY-RUN — sujet : %s", sujet)
        print(sujet)
        print(corps)
        return {'statut': 'dry_run', 'nb_alertes': len(alertes),
                'sujet': sujet, 'corps': corps}

    smtp = get_parametres_smtp()
    if not smtp.get('smtp_host') or not smtp.get('smtp_user'):
        _log.warning("%s — rappel non envoyé.", smtp.get('envoi_desactive_motif') or "SMTP non configuré (Paramètres)")
        return {'statut': 'smtp_absent', 'nb_alertes': len(alertes)}

    dest = _resoudre_destinataire(smtp, get_parametre)
    if not dest:
        _log.warning("Aucun destinataire résolu — rappel non envoyé.")
        return {'statut': 'destinataire_absent', 'nb_alertes': len(alertes)}

    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    try:
        msg = MIMEMultipart()
        msg['From'] = smtp['smtp_user']
        msg['To'] = dest
        msg['Subject'] = sujet
        msg.attach(MIMEText(corps, 'plain', 'utf-8'))
        with smtplib.SMTP(smtp['smtp_host'], int(smtp.get('smtp_port', 587)),
                          timeout=15) as server:
            if smtp.get('smtp_tls', '1') == '1':
                server.starttls()
            server.login(smtp['smtp_user'], smtp['smtp_password'])
            server.sendmail(smtp['smtp_user'], [dest], msg.as_string())
        _log.info("Rappel envoyé à %s (%d alerte(s)).", dest, len(alertes))
        return {'statut': 'envoye', 'nb_alertes': len(alertes), 'dest': dest}
    except Exception as exc:  # noqa: BLE001 — on log et on sort proprement (cron)
        _log.error("Échec d'envoi du rappel : %s", exc, exc_info=True)
        return {'statut': 'erreur_smtp', 'nb_alertes': len(alertes), 'erreur': str(exc)}

def main(argv=None):
    parser = argparse.ArgumentParser(description="Rappel quotidien des alertes.")
    parser.add_argument('--dry-run', action='store_true',
                        help="Affiche le rappel sans envoyer d'email.")
    args = parser.parse_args(argv)
    res = envoyer_rappel(dry_run=args.dry_run)

    return 0

if __name__ == '__main__':
    sys.exit(main())
