"""Documentation retirée de la version publique."""

import hashlib
import logging
import time
from datetime import date

logger = logging.getLogger(__name__)

_token_cache = {
    'access_token': None,
    'expires_at': 0,
}

PISTE_TOKEN_URL = 'https://oauth.piste.gouv.fr/api/oauth/token'
PISTE_API_BASE  = 'https://api.piste.gouv.fr/dila/legifrance/lf-engine-app'

CONSEQUENCES_PAR_MODULE = {
    'revision':       "Vérifier la méthode de calcul de révision IRL — le plafond ou l'indice de référence a peut-être changé.",
    'quittances':     "Vérifier les mentions obligatoires sur vos quittances (contenu, délai, format).",
    'depot_garantie': "Vérifier le délai et les pénalités de restitution du dépôt de garantie.",
    'preavis':        "Vérifier la durée de préavis applicable selon la zone (tendue / normale) et le motif du congé.",
    'charges':        "Vérifier la liste des charges récupérables et les modalités de régularisation annuelle.",
    'encadrement':    "Vérifier les loyers de référence — l'arrêté préfectoral est révisé chaque année.",
    'bail':           "Vérifier les clauses obligatoires du bail type (annexes, mentions légales).",
    'fiscalite':      "Vérifier les seuils micro-foncier, taux d'abattement et plafonds LMNP/LMP.",
    'autre':          "Consulter le texte sur Légifrance et évaluer l'impact sur vos pratiques.",
}

ARTICLES_SUIVIS = [

    {'legifrance_id': 'LEGIARTI000039369598', 'reference': 'Art. 3 loi 89-462',     'module_concerne': 'bail',           'titre': 'Contenu du contrat de location'},
    {'legifrance_id': 'LEGIARTI000051748585', 'reference': 'Art. 7 loi 89-462',     'module_concerne': 'bail',           'titre': 'Obligations du locataire'},
    {'legifrance_id': 'LEGIARTI000028777184', 'reference': 'Art. 7-1 loi 89-462',   'module_concerne': 'autre',          'titre': 'Prescription des actions nées du bail (3 ans ; 1 an pour la révision du loyer)'},
    {'legifrance_id': 'LEGIARTI000028806675', 'reference': 'Art. 10 loi 89-462',    'module_concerne': 'bail',           'titre': 'Durée et renouvellement du bail'},
    {'legifrance_id': 'LEGIARTI000047900030', 'reference': 'Art. 15 loi 89-462',    'module_concerne': 'preavis',        'titre': 'Congé (préavis bailleur et locataire)'},
    {'legifrance_id': 'LEGIARTI000043977085', 'reference': 'Art. 17-1 loi 89-462',  'module_concerne': 'revision',       'titre': 'Révision du loyer (IRL)'},
    {'legifrance_id': 'LEGIARTI000028806698', 'reference': 'Art. 21 loi 89-462',    'module_concerne': 'quittances',     'titre': 'Quittance de loyer'},
    {'legifrance_id': 'LEGIARTI000028806696', 'reference': 'Art. 22 loi 89-462',    'module_concerne': 'depot_garantie', 'titre': 'Dépôt de garantie'},
    {'legifrance_id': 'LEGIARTI000028806691', 'reference': 'Art. 22-2 loi 89-462',  'module_concerne': 'bail',           'titre': 'Pièces justificatives exigibles du candidat locataire et de sa caution'},
    {'legifrance_id': 'LEGIARTI000041587263', 'reference': 'Art. 23 loi 89-462',    'module_concerne': 'charges',        'titre': 'Charges récupérables'},
    {'legifrance_id': 'LEGIARTI000047900019', 'reference': 'Art. 24 loi 89-462',    'module_concerne': 'autre',          'titre': 'Clause résolutoire (impayés)'},
    {'legifrance_id': 'LEGIARTI000028779189', 'reference': 'Art. 25-7 loi 89-462',  'module_concerne': 'bail',           'titre': 'Meublé — durée et renouvellement'},

    {'legifrance_id': 'LEGIARTI000055125155', 'reference': 'Art. 140 loi ELAN',     'module_concerne': 'encadrement',    'titre': 'Encadrement des loyers (expérimentation)'},

    {'legifrance_id': 'LEGIARTI000025842591', 'reference': 'Art. 8 CGI',            'module_concerne': 'fiscalite',      'titre': 'Sociétés de personnes, dont les SCI non soumises à l\'IS — imposition des associés'},
    {'legifrance_id': 'LEGIARTI000053544766', 'reference': 'Art. 32 CGI',           'module_concerne': 'fiscalite',      'titre': 'Micro-foncier — abattement 30%'},
    {'legifrance_id': 'LEGIARTI000054373853', 'reference': 'Art. 50-0 CGI',         'module_concerne': 'fiscalite',      'titre': 'Micro-BIC — seuils LMNP'},
]

def _get_api_keys():
    """Documentation retirée de la version publique."""
    import os

    env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
    if os.path.exists(env_file):
        try:
            with open(env_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, _, val = line.partition('=')
                        os.environ.setdefault(key.strip(), val.strip())
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (legifrance_api.py:_get_api_keys) — dette 12d", exc_info=True)
            pass

    client_id     = os.environ.get('PISTE_CLIENT_ID', '')
    client_secret = os.environ.get('PISTE_CLIENT_SECRET', '')
    if client_id and client_secret:
        return client_id, client_secret

    try:
        from database import get_parametre  # noqa: PLC0415
        client_id     = get_parametre('piste_client_id', '')
        client_secret = get_parametre('piste_client_secret', '')
        return client_id, client_secret
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (legifrance_api.py:_get_api_keys) — dette 12d", exc_info=True)
        return '', ''

def api_configuree() -> bool:
    """Documentation retirée de la version publique."""
    client_id, client_secret = _get_api_keys()
    return bool(client_id and client_secret)

def _obtenir_token():
    """Documentation retirée de la version publique."""

    if _token_cache['access_token'] and time.time() < _token_cache['expires_at'] - 60:
        return _token_cache['access_token']

    client_id, client_secret = _get_api_keys()
    if not client_id or not client_secret:
        logger.error("Clés API PISTE non configurées")
        return None

    try:
        import requests  # noqa: PLC0415
    except ImportError:
        logger.error("Module 'requests' non installé — pip install requests")
        return None

    try:
        resp = requests.post(
            PISTE_TOKEN_URL,
            data={
                'grant_type':    'client_credentials',
                'client_id':     client_id,
                'client_secret': client_secret,
                'scope':         'openid',
            },
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        _token_cache['access_token'] = data['access_token']
        _token_cache['expires_at']   = time.time() + data.get('expires_in', 3600)

        logger.info("Token PISTE obtenu avec succès (expire dans %ds)", data.get('expires_in', 3600))
        return data['access_token']

    except requests.exceptions.ConnectionError:
        logger.error("Impossible de se connecter à oauth.piste.gouv.fr — vérifiez votre connexion internet")
        return None
    except requests.exceptions.HTTPError as e:
        logger.error("Erreur HTTP lors de l'obtention du token PISTE : %s — %s",
                     e.response.status_code, e.response.text[:500])
        return None
    except Exception as e:
        logger.error("Erreur inattendue lors de l'obtention du token : %s", e)
        return None

def connexion_active() -> bool:
    """Documentation retirée de la version publique."""
    if not api_configuree():
        return False
    token = _obtenir_token()
    return token is not None

def recuperer_article(legifrance_id: str):
    """Documentation retirée de la version publique."""
    token = _obtenir_token()
    if not token:
        return None

    try:
        import requests  # noqa: PLC0415
    except ImportError:
        logger.error("Module 'requests' non installé")
        return None

    try:
        resp = requests.post(
            f'{PISTE_API_BASE}/consult/getArticle',
            json={'id': legifrance_id},
            headers={
                'Authorization': f'Bearer {token}',
                'Content-Type':  'application/json',
            },
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()

        article = data.get('article', {})
        return {
            'id':         article.get('id', legifrance_id),
            'texte':      article.get('texte', ''),
            'etat':       article.get('etat', ''),
            'titre':      article.get('titre', ''),
            'date_debut': article.get('dateDebut', ''),
            'date_fin':   article.get('dateFin', ''),
            'num':        article.get('num', ''),
            'texte_id':   article.get('idTexte', ''),
        }

    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            logger.warning("Article %s non trouvé sur Légifrance (404)", legifrance_id)
        elif e.response.status_code == 429:
            logger.warning("Rate limit PISTE atteint — réessayez plus tard")
        else:
            logger.error("Erreur HTTP %s pour article %s : %s",
                         e.response.status_code, legifrance_id, e.response.text[:300])
        return None
    except Exception as e:
        logger.error("Erreur lors de la récupération de l'article %s : %s", legifrance_id, e)
        return None

ETAT_EN_VIGUEUR = 'VIGUEUR'
MESSAGE_VERIFICATION_IMPOSSIBLE = (
    "Vérification impossible : l'état de l'article n'a pas pu être lu."
)

def _etat_normalise(etat) -> str:
    """Documentation retirée de la version publique."""
    if not isinstance(etat, str):
        return ''
    etat = etat.strip().upper()
    if not etat or not all(c.isalpha() or c == '_' for c in etat):
        return ''
    return etat

ETATS_CONNUS_PREFIXES = ('ABROGE', 'MODIFIE')
MESSAGE_ETAT_INCONNU = (
    "État inconnu pour la version suivie ({etat}) : vérifiez le texte en vigueur."
)

def _etat_connu(etat: str) -> bool:
    """Documentation retirée de la version publique."""
    return etat == ETAT_EN_VIGUEUR or etat.startswith(ETATS_CONNUS_PREFIXES)

def _libelle_etat(etat: str) -> str:
    """Documentation retirée de la version publique."""
    if etat.startswith('ABROGE'):
        return 'abrogé'
    if etat.startswith('MODIFIE'):
        return 'modifié'
    return 'plus en vigueur'

def verifier_modifications_article(legifrance_id: str, hash_precedent: str) -> dict:
    """Documentation retirée de la version publique."""
    article = recuperer_article(legifrance_id)
    if not article:
        return {
            'succes': False, 'modifie': False,
            'nouveau_hash': '', 'texte': '', 'etat': '',
            'erreur': f"Impossible de récupérer l'article {legifrance_id}",
        }

    etat = _etat_normalise(article.get('etat'))
    if not etat:

        return {
            'succes': False, 'modifie': False,
            'nouveau_hash': '', 'texte': '', 'etat': '',
            'erreur': MESSAGE_VERIFICATION_IMPOSSIBLE,
        }

    texte        = article.get('texte') or ''
    nouveau_hash = hashlib.sha256(texte.encode('utf-8')).hexdigest()
    modifie      = bool(hash_precedent and nouveau_hash != hash_precedent) or etat != ETAT_EN_VIGUEUR

    return {
        'succes':       True,
        'modifie':      modifie,
        'nouveau_hash': nouveau_hash,
        'texte':        texte,
        'etat':         etat,
        'date_debut':   article.get('date_debut', ''),
        'erreur':       '',
    }

def verifier_tous_les_textes() -> dict:
    """Documentation retirée de la version publique."""
    from database import get_db  # noqa: PLC0415

    if not api_configuree():
        return {
            'verifies': 0, 'modifies': 0, 'erreurs': 0,
            'details': [], 'message': "API PISTE non configurée",
        }

    conn = get_db()
    textes = conn.execute("""
        SELECT id_texte, reference, titre, legifrance_id, hash_contenu,
               module_concerne, statut, alerte_modification
        FROM textes_juridiques
        WHERE legifrance_id IS NOT NULL AND legifrance_id != ''
          AND statut = 'En vigueur'
    """).fetchall()

    resultats = {'verifies': 0, 'modifies': 0, 'erreurs': 0, 'details': []}

    for t in textes:
        lid       = t['legifrance_id']
        hash_prec = t['hash_contenu'] or ''

        result = verifier_modifications_article(lid, hash_prec)

        detail = {
            'id_texte':      t['id_texte'],
            'reference':     t['reference'],
            'legifrance_id': lid,
        }

        if result['succes']:
            resultats['verifies'] += 1
            detail['succes']  = True
            detail['modifie'] = result['modifie']

            conn.execute("""
                UPDATE textes_juridiques
                SET hash_contenu = ?,
                    date_derniere_verification = ?,
                    alerte_modification = ?
                WHERE id_texte = ?
            """, (
                result['nouveau_hash'],
                date.today().isoformat(),
                1 if result['modifie'] else (t['alerte_modification'] or 0),
                t['id_texte'],
            ))

            if result['modifie']:
                resultats['modifies'] += 1
                if result.get('etat') == ETAT_EN_VIGUEUR:
                    detail['message'] = f"⚠ MODIFICATION DÉTECTÉE — {t['reference']}"
                elif not _etat_connu(result.get('etat') or ''):
                    detail['message'] = MESSAGE_ETAT_INCONNU.format(etat=result.get('etat'))
                else:
                    detail['message'] = (
                        f"⚠ MODIFICATION DÉTECTÉE — {t['reference']} : la version suivie "
                        f"est {_libelle_etat(result.get('etat') or '')}"
                    )
                logger.warning("Modification détectée : %s (%s)", t['reference'], lid)

                if result.get('etat') == 'ABROGE':
                    conn.execute(
                        "UPDATE textes_juridiques SET statut = 'Abrogé' WHERE id_texte = ?",
                        (t['id_texte'],)
                    )
                    detail['message'] += " [ABROGÉ]"
            else:
                detail['message'] = f"✓ Inchangé — {t['reference']}"
        else:
            resultats['erreurs'] += 1
            detail['succes']  = False
            detail['message'] = result['erreur']

        resultats['details'].append(detail)

        time.sleep(0.5)

    conn.commit()
    conn.close()

    resultats['message'] = (
        f"Vérification terminée : {resultats['verifies']} texte(s) vérifié(s), "
        f"{resultats['modifies']} modification(s) détectée(s), "
        f"{resultats['erreurs']} erreur(s)."
    )
    return resultats

def initialiser_articles_suivis():
    """Documentation retirée de la version publique."""
    import uuid
    from database import get_db  # noqa: PLC0415

    conn = get_db()
    for art in ARTICLES_SUIVIS:
        exists = conn.execute(
            "SELECT 1 FROM textes_juridiques WHERE legifrance_id = ?",
            (art['legifrance_id'],)
        ).fetchone()
        if not exists:
            conn.execute("""
                INSERT INTO textes_juridiques
                    (id_texte, reference, titre, module_concerne, statut, legifrance_id,
                     hash_contenu, date_derniere_verification, alerte_modification)
                VALUES (?, ?, ?, ?, 'En vigueur', ?, '', '', 0)
            """, (
                str(uuid.uuid4())[:8],
                art['reference'],
                art['titre'],
                art['module_concerne'],
                art['legifrance_id'],
            ))
    conn.commit()
    conn.close()

def url_legifrance(legifrance_id: str) -> str:
    """Documentation retirée de la version publique."""
    lid = (legifrance_id or '').strip()
    if lid.startswith('LEGIARTI'):
        return f'https://www.legifrance.gouv.fr/codes/article_lc/{lid}'
    elif lid.startswith('LEGITEXT'):
        return f'https://www.legifrance.gouv.fr/loda/id/{lid}'
    elif lid.startswith('JORFTEXT'):
        return f'https://www.legifrance.gouv.fr/jorf/id/{lid}'
    return 'https://www.legifrance.gouv.fr'

def texte_necessite_verification(texte_row) -> bool:
    """Documentation retirée de la version publique."""
    dernier = (texte_row['date_derniere_verification'] or '').strip()
    if not dernier:
        return True
    try:
        d = date.fromisoformat(dernier)
        premier_du_mois = date.today().replace(day=1)
        return d < premier_du_mois
    except ValueError:
        return True

def get_textes_a_verifier(textes) -> list:
    """Documentation retirée de la version publique."""
    a_verifier = []
    for t in textes:
        if not texte_necessite_verification(t):
            continue
        module = t['module_concerne'] or 'autre'
        a_verifier.append({
            **dict(t),
            'url_legifrance': url_legifrance(t['legifrance_id'] or ''),
            'consequence':    CONSEQUENCES_PAR_MODULE.get(module, CONSEQUENCES_PAR_MODULE['autre']),
        })
    return a_verifier
