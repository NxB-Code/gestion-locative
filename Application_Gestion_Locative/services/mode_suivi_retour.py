from markupsafe import Markup, escape

from database import (
    fetchone,
    get_db_context,
    enregistrer_action,
    impact_mode_suivi,
    normaliser_mode_suivi,
)

_CONFIGS = {
    'societe': {
        'table': 'societes',
        'id_col': 'id_societe',
        'champ': 'mode_suivi_defaut',
        'label_champ': "mode de suivi par defaut de la societe",
        'url_modif': 'societes.societes_modifier',
        'url_param': 'id_societe',
        'autoriser_vide': False,
    },
    'bien': {
        'table': 'biens',
        'id_col': 'id_bien',
        'champ': 'mode_suivi_override',
        'label_champ': "mode de suivi propre au bien",
        'url_modif': 'biens.biens_modifier',
        'url_param': 'id_bien',
        'autoriser_vide': True,
    },
}

def _details_dict(detail):
    resultat = {}
    for morceau in str(detail or '').split(';'):
        if '=' not in morceau:
            continue
        cle, valeur = morceau.split('=', 1)
        resultat[cle.strip()] = valeur.strip()
    return resultat

def _normaliser_valeur(entite_type, valeur):
    config = _CONFIGS[entite_type]
    if config['autoriser_vide'] and str(valeur or '').strip() == 'heritage':
        valeur = ''
    return normaliser_mode_suivi(
        valeur,
        autoriser_vide=config['autoriser_vide'],
    )

def _valeur_audit(detail, entite_type):
    config = _CONFIGS[entite_type]
    valeurs = _details_dict(detail)
    if config['champ'] not in valeurs:
        return None
    try:
        return _normaliser_valeur(entite_type, valeurs[config['champ']])
    except ValueError:
        return None

def _valeur_audit_affichee(entite_type, valeur):
    if entite_type == 'bien' and not valeur:
        return 'heritage'
    return valeur

def _libelle_valeur(entite_type, valeur):
    if entite_type == 'bien' and not valeur:
        return "Heritage societe"
    return impact_mode_suivi(valeur)['label']

def _dernier_audit_champ(entite_type, entite_id):
    config = _CONFIGS[entite_type]
    motif = f"%{config['champ']}=%"
    return fetchone(
        """
        SELECT id_action
        FROM journal_audit
        WHERE type_action='modification'
          AND entite_type=?
          AND entite_id=?
          AND detail_avant LIKE ?
          AND detail_apres LIKE ?
        ORDER BY id_action DESC
        LIMIT 1
        """,
        (entite_type, str(entite_id), motif, motif),
    )

def retour_mode_suivi_pour_audit(id_action):
    audit = fetchone(
        "SELECT * FROM journal_audit WHERE id_action=?",
        (id_action,),
    )
    if not audit or audit.get('type_action') != 'modification':
        return None

    entite_type = audit.get('entite_type') or ''
    if entite_type not in _CONFIGS:
        return None

    entite_id = str(audit.get('entite_id') or '')
    if not entite_id:
        return None

    avant = _valeur_audit(audit.get('detail_avant'), entite_type)
    apres = _valeur_audit(audit.get('detail_apres'), entite_type)
    if avant is None or apres is None:
        return None

    config = _CONFIGS[entite_type]
    row = fetchone(
        f"SELECT {config['id_col']}, {config['champ']} FROM {config['table']} WHERE {config['id_col']}=?",
        (entite_id,),
    )
    if not row:
        return {
            'audit_id': audit['id_action'],
            'applicable': False,
            'raison': "L'enregistrement concerne n'existe plus.",
        }

    try:
        courant = normaliser_mode_suivi(
            row.get(config['champ']),
            autoriser_vide=config['autoriser_vide'],
        )
    except ValueError:
        courant = row.get(config['champ']) or ''

    dernier = _dernier_audit_champ(entite_type, entite_id)
    est_dernier = bool(dernier and int(dernier['id_action']) == int(audit['id_action']))
    valeur_actuelle_ok = courant == apres
    applicable = est_dernier and valeur_actuelle_ok
    if not est_dernier:
        raison = "Ce n'est plus le dernier changement de mode de suivi."
    elif not valeur_actuelle_ok:
        raison = "Le reglage actuel ne correspond plus a la valeur apres audit."
    else:
        raison = ''

    return {
        'audit_id': audit['id_action'],
        'entite_type': entite_type,
        'entite_id': entite_id,
        'champ': config['champ'],
        'label_champ': config['label_champ'],
        'avant': avant,
        'apres': apres,
        'courant': courant,
        'avant_affiche': _valeur_audit_affichee(entite_type, avant),
        'apres_affiche': _valeur_audit_affichee(entite_type, apres),
        'avant_label': _libelle_valeur(entite_type, avant),
        'apres_label': _libelle_valeur(entite_type, apres),
        'url_modif': config['url_modif'],
        'url_param': config['url_param'],
        'applicable': applicable,
        'raison': raison,
    }

def enrichir_retours_mode_suivi(entries):
    for entry in entries:
        info = retour_mode_suivi_pour_audit(entry.get('id_action'))
        if info and info.get('applicable'):
            entry['retour_mode_suivi'] = info
    return entries

def annuler_mode_suivi_depuis_audit(id_action, *, ip_source=''):
    info = retour_mode_suivi_pour_audit(id_action)
    if not info:
        return False, "Aucun retour arriere de mode de suivi n'est disponible pour cette trace."
    if not info.get('applicable'):
        return False, f"Retour impossible : {info.get('raison')}"

    config = _CONFIGS[info['entite_type']]
    avant = info['avant']
    apres = info['apres']
    entite_id = info['entite_id']
    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            f"""
            UPDATE {config['table']}
            SET {config['champ']}=?
            WHERE {config['id_col']}=?
              AND COALESCE({config['champ']}, '')=?
            """,
            (avant, entite_id, apres),
        )
        if cur.rowcount != 1:
            return False, "Retour impossible : le reglage a change entre-temps."

    enregistrer_action(
        'retour_arriere',
        info['entite_type'],
        entite_id,
        f"Retour arriere {info['label_champ']}",
        detail_avant=(
            f"audit_source={info['audit_id']}; {config['champ']}={info['apres_affiche']}"
        ),
        detail_apres=(
            f"audit_source={info['audit_id']}; {config['champ']}={info['avant_affiche']}"
        ),
        ip_source=ip_source,
    )
    return True, (
        "Ancien reglage restaure : "
        f"{info['apres_label']} -> {info['avant_label']}."
    )

def _safe_next_url(next_url, defaut='/journal'):

    from services.navigation_unifiee import _url_locale
    return _url_locale(str(next_url or '').strip()) or defaut

def flasher_retour_mode_suivi(audit_id, *, next_url):
    info = retour_mode_suivi_pour_audit(audit_id)
    if not info or not info.get('applicable'):
        return

    from flask import flash, url_for
    from flask_wtf.csrf import generate_csrf

    action_url = url_for('parametres.journal_retour_mode_suivi', id_action=audit_id)
    message = Markup(
        "Mode de suivi modifie. "
        "<form method=\"post\" class=\"d-inline ms-2\" action=\"{action}\" "
        "onsubmit=\"return confirm('Restaurer le reglage precedent de mode de suivi ?')\">"
        "<input type=\"hidden\" name=\"csrf_token\" value=\"{csrf}\">"
        "<input type=\"hidden\" name=\"confirmation_retour_mode_suivi\" value=\"1\">"
        "<input type=\"hidden\" name=\"next\" value=\"{next_url}\">"
        "<button type=\"submit\" class=\"btn btn-sm btn-outline-primary\">"
        "Revenir a l'ancien reglage"
        "</button>"
        "</form>"
    ).format(
        action=escape(action_url),
        csrf=escape(generate_csrf()),
        next_url=escape(_safe_next_url(next_url)),
    )
    flash(message, 'info')
