"""Documentation retirée de la version publique."""
import os
import hashlib
from datetime import date, datetime
from db.core import get_db_context, fetchall, fetchone, execute

MODULES_JURIDIQUES = [
    ('revision',        'Révision IRL'),
    ('quittances',      'Quittances'),
    ('depot_garantie',  'Dépôt de garantie'),
    ('preavis',         'Préavis / Congé'),
    ('charges',         'Charges récupérables'),
    ('encadrement',     'Encadrement des loyers'),
    ('bail',            'Bail / Contrat'),
    ('autre',           'Autre'),
]

_CONTENU_ZONE_TENDUE_HISTORIQUE = (
    "Ce décret définit la liste des agglomérations dans lesquelles s'applique le régime "
    "dérogatoire de la zone tendue (préavis réduit, plafond DG meublé, etc.). "
    ""
    "La zone tendue implique notamment : "
    "préavis locataire réduit à 1 mois, "
    "dépôt de garantie plafonné à 2 mois pour les meublés (contre 1 mois pour le nu), "
    "application du dispositif d'encadrement des loyers si l'agglomération est également en zone d'expérimentation."
)

def _actualiser_aide_zone_tendue(texte):

    if not texte:
        return texte
    resultat = dict(texte)
    if (resultat.get('id_texte') == 'DECRET-ZONES-TENDUES-2013'
            and resultat.get('contenu') == _CONTENU_ZONE_TENDUE_HISTORIQUE):
        resultat['contenu'] = (
            "La zone tendue concerne notamment le préavis réduit du locataire. "
            "En habitation principale, le plafond du dépôt dépend du régime : "
            "un mois de loyer HC en vide, deux mois en meublé, indépendamment de la zone tendue. "
            "Aucun dépôt de garantie en bail mobilité. L'encadrement local par références "
            "suppose de vérifier le dispositif applicable à la commune."
        )
    return resultat

def get_textes_juridiques(statut=None, module=None):
    conds, params = [], []
    if statut:
        conds.append("statut=?"); params.append(statut)
    if module:
        conds.append("module_concerne=?"); params.append(module)
    where = (" WHERE " + " AND ".join(conds)) if conds else ""
    return [_actualiser_aide_zone_tendue(t) for t in fetchall(
        "SELECT * FROM textes_juridiques" + where +
        " ORDER BY module_concerne, date_entree_vigueur DESC",
        params
    )]

def get_texte_juridique(id_texte):
    return _actualiser_aide_zone_tendue(fetchone("SELECT * FROM textes_juridiques WHERE id_texte=?", (id_texte,)))

def get_texte_applicable(module, date_ref):
    """Documentation retirée de la version publique."""
    return _actualiser_aide_zone_tendue(fetchone("""
        SELECT * FROM textes_juridiques
        WHERE module_concerne=?
          AND (date_entree_vigueur = '' OR date_entree_vigueur <= ?)
          AND (date_abrogation    = '' OR date_abrogation    >  ?)
        ORDER BY date_entree_vigueur DESC
        LIMIT 1
    """, (module, date_ref, date_ref)))

def get_stats_textes_juridiques():
    row = fetchone("""
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN statut='En vigueur' THEN 1 ELSE 0 END) AS en_vigueur,
            SUM(CASE WHEN statut='Abrogé'     THEN 1 ELSE 0 END) AS abroges,
            COUNT(DISTINCT module_concerne)                       AS nb_modules
        FROM textes_juridiques
    """)
    return dict(row) if row else {'total': 0, 'en_vigueur': 0, 'abroges': 0, 'nb_modules': 0}

def upsert_texte_juridique(data):
    now = date.today().isoformat()
    existing = get_texte_juridique(data['id_texte'])
    if existing:
        execute("""UPDATE textes_juridiques SET
            reference=?, titre=?, contenu=?, module_concerne=?,
            date_entree_vigueur=?, date_abrogation=?, statut=?,
            source_url=?, notes=?, date_modification=?
            WHERE id_texte=?""",
            (data['reference'], data['titre'], data['contenu'],
             data['module_concerne'], data['date_entree_vigueur'],
             data['date_abrogation'], data['statut'],
             data['source_url'], data['notes'], now,
             data['id_texte']))
    else:
        execute("""INSERT INTO textes_juridiques
            (id_texte, reference, titre, contenu, module_concerne,
             date_entree_vigueur, date_abrogation, statut,
             source_url, notes, date_creation, date_modification)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (data['id_texte'], data['reference'], data['titre'],
             data['contenu'], data['module_concerne'],
             data['date_entree_vigueur'], data['date_abrogation'],
             data['statut'], data['source_url'], data['notes'],
             now, now))

def delete_texte_juridique(id_texte):
    execute("DELETE FROM textes_juridiques WHERE id_texte=?", (id_texte,))

def get_textes_avec_legifrance_id():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT * FROM textes_juridiques
        WHERE statut = 'En vigueur'
          AND legifrance_id IS NOT NULL
          AND legifrance_id != ''
        ORDER BY module_concerne, titre
    """)

def get_alertes_juridiques():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT * FROM textes_juridiques
        WHERE alerte_modification = 1
        ORDER BY module_concerne, titre
    """)

def marquer_alerte_juridique(id_texte: str, new_hash: str):
    """Documentation retirée de la version publique."""
    execute("""UPDATE textes_juridiques
               SET alerte_modification=1,
                   hash_contenu=?,
                   date_derniere_verification=?,
                   date_modification=?
               WHERE id_texte=?""",
            (new_hash, date.today().isoformat(), date.today().isoformat(), id_texte))

def initialiser_hash_texte(id_texte: str, new_hash: str):
    """Documentation retirée de la version publique."""
    execute("""UPDATE textes_juridiques
               SET hash_contenu=?,
                   date_derniere_verification=?,
                   date_modification=?
               WHERE id_texte=?""",
            (new_hash, date.today().isoformat(), date.today().isoformat(), id_texte))

def marquer_verifie_juridique(id_texte: str):
    """Documentation retirée de la version publique."""
    execute("""UPDATE textes_juridiques
               SET alerte_modification=0,
                   date_modification=?
               WHERE id_texte=?""",
            (date.today().isoformat(), id_texte))

def get_nb_alertes_juridiques() -> int:
    """Documentation retirée de la version publique."""
    row = fetchone("SELECT COUNT(*) AS n FROM textes_juridiques WHERE alerte_modification=1")
    return row['n'] if row else 0

def add_rss_alerte(titre: str, lien: str, date_publication: str):
    """Documentation retirée de la version publique."""
    existing = fetchone("SELECT id FROM rss_alertes WHERE titre=?", (titre,))
    if not existing:
        execute("""INSERT INTO rss_alertes (titre, lien, date_publication, date_detection)
                   VALUES (?, ?, ?, ?)""",
                (titre, lien, date_publication, date.today().isoformat()))

def get_rss_alertes():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT * FROM rss_alertes
        WHERE traite = 0
        ORDER BY date_detection DESC
    """)

def marquer_rss_traite(id_alerte: int):
    """Documentation retirée de la version publique."""
    execute("UPDATE rss_alertes SET traite=1 WHERE id=?", (id_alerte,))

def get_nb_rss_alertes() -> int:
    """Documentation retirée de la version publique."""
    row = fetchone("SELECT COUNT(*) AS n FROM rss_alertes WHERE traite=0")
    return row['n'] if row else 0

TEXTES_JURIDIQUES_DEFAUT = [
    {
        'titre': 'Art. 17-1 — Révision du loyer (IRL)',
        'legifrance_id': 'LEGIARTI000043977085',
        'module_concerne': 'revision',
        'description': 'Conditions et délai de révision annuelle du loyer. Forclusion à 12 mois.',
    },
    {
        'titre': 'Art. 22 — Dépôt de garantie',
        'legifrance_id': 'LEGIARTI000028806696',
        'module_concerne': 'depot_garantie',
        'description': 'Montant max, délai restitution (1 ou 2 mois), pénalité 10%/mois.',
    },
    {
        'titre': 'Art. 15-I — Congé et préavis',
        'legifrance_id': 'LEGIARTI000047900030',
        'module_concerne': 'preavis',
        'description': 'Durée de préavis bailleur (6 mois) et locataire (3 mois, 1 mois zone tendue).',
    },
    {
        'titre': 'Art. 23 — Charges récupérables',
        'legifrance_id': 'LEGIARTI000041587263',
        'module_concerne': 'charges',
        'description': 'Régularisation annuelle, justificatifs, provisions mensuelles.',
    },
    {
        'titre': 'Art. 3 — Contenu du contrat de bail',
        'legifrance_id': 'LEGIARTI000039369598',
        'module_concerne': 'bail',
        'description': 'Mentions obligatoires du bail type (décret 2015-587).',
    },
    {
        'titre': 'Art. 7 — Obligations du locataire',
        'legifrance_id': 'LEGIARTI000051748585',
        'module_concerne': 'bail',
        'description': 'Paiement loyer, assurance, entretien, usage paisible.',
    },
    {
        'titre': 'Art. 6 — Obligations du bailleur',
        'legifrance_id': 'LEGIARTI000043977105',
        'module_concerne': 'bail',
        'description': 'Logement décent, entretien, jouissance paisible.',
    },
    {
        'titre': 'Art. 24 — Clause résolutoire',
        'legifrance_id': 'LEGIARTI000047900019',
        'module_concerne': 'bail',
        'description': 'Résiliation pour impayé : effet six semaines après un commandement de payer infructueux (deux mois pour un bail conclu avant le 29 juillet 2023).',
    },
    {
        'titre': 'Décret 2015-587 — Bail type',
        'legifrance_id': 'JORFTEXT000030649868',
        'module_concerne': 'bail',
        'description': 'Modèle type de bail, notice information locataire.',
    },
    {
        'titre': 'Art. 25-3 à 25-11 — Location meublée',
        'legifrance_id': 'LEGIARTI000043977079',
        'module_concerne': 'bail',
        'description': 'Régime spécifique meublé : durée 1 an, préavis 1 mois, inventaire.',
    },
    {
        'titre': 'Décret 87-713 — Charges récupérables',
        'legifrance_id': 'LEGITEXT000006066149',
        'module_concerne': 'charges',
        'description': 'Liste exhaustive des charges récupérables sur le locataire.',
    },
    {
        'titre': 'Loi n° 89-462, art. 6 (modifié par la loi n° 2021-1104 du 22 août 2021, art. 160) — Interdiction DPE G (2025), F (2028), E (2034)',
        'legifrance_id': 'LEGIARTI000043957922',
        'module_concerne': 'autre',
        'description': "Calendrier d'interdiction de location selon classe DPE.",
    },
]

def initialiser_textes_juridiques_defaut():
    """Documentation retirée de la version publique."""
    import uuid as _uuid
    aujourd_hui = date.today().isoformat()

    for t in TEXTES_JURIDIQUES_DEFAUT:
        lid = t['legifrance_id']
        existing = fetchone(
            "SELECT id_texte FROM textes_juridiques WHERE legifrance_id=?", (lid,)
        )
        if existing:
            continue
        id_texte = f"TXT-{_uuid.uuid4().hex[:8].upper()}"
        execute("""INSERT INTO textes_juridiques
            (id_texte, reference, titre, contenu, module_concerne,
             date_entree_vigueur, date_abrogation, statut,
             source_url, notes, legifrance_id, date_creation, date_modification)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (id_texte,
             t.get('description', ''),
             t['titre'],
             t.get('description', ''),
             t['module_concerne'],
             '', '', 'En vigueur', '', '',
             lid,
             aujourd_hui, aujourd_hui))

def seed_textes_juridiques():
    """Documentation retirée de la version publique."""
    textes_initiaux = [
        {
            'id_texte': 'LOI89-ART17-1-IRL',
            'reference': 'Art. 17-1, Loi n°89-462 du 6 juillet 1989',
            'titre': 'Révision annuelle du loyer (IRL)',
            'contenu': (
                "Lorsque le contrat de location prévoit la révision du loyer, celle-ci intervient chaque année "
                "à la date convenue entre les parties ou, à défaut, au terme de chaque année du contrat. "
                "La variation du loyer ne peut excéder, à la hausse comme à la baisse, la variation d'un indice "
                "de référence des loyers (IRL) publié par l'INSEE chaque trimestre. "
                "La révision ne peut être demandée pour une période antérieure à un an avant la date à laquelle "
                "elle aurait dû prendre effet (délai de forclusion)."
            ),
            'module_concerne': 'revision',
            'date_entree_vigueur': '2005-01-01',
            'date_abrogation': '',
            'statut': 'En vigueur',
            'source_url': 'https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000043977085',
            'notes': '',
            'legifrance_id': 'LEGIARTI000043977085',
        },
        {
            'id_texte': 'LOI22-1158-PLAFOND-IRL',
            'reference': 'Loi n°2022-1158 du 16 août 2022 + Loi n°2023-568 du 7 juillet 2023',
            'titre': 'Plafonnement exceptionnel IRL à 3,5 % (bouclier loyer)',
            'contenu': (
                "À titre exceptionnel, la variation annuelle de l'IRL ne pouvait excéder 3,5 % en métropole "
                "pour les indices du 3e trimestre 2022 au 1er trimestre 2024. "
                "Ce plafonnement a été instauré par la loi n°2022-1158 du 16 août 2022 et prolongé "
                "par la loi n°2023-568 du 7 juillet 2023. "
                "Les indices publiés pour ces trimestres l'intègrent déjà ; les indices suivants ne sont plus plafonnés."
            ),
            'module_concerne': 'revision',
            'date_entree_vigueur': '2022-08-16',
            'date_abrogation': '2024-04-01',
            'statut': 'Abrogé',
            'source_url': 'https://www.anil.org/aj-plafonnement-evolution-indice-reference-loyer/',
            'notes': "Le plafond porte sur la fixation de l'indice publié, pas sur le calcul du bailleur.",
            'legifrance_id': '',
        },
        {
            'id_texte': 'LOI89-ART15-PREAVIS',
            'reference': 'Art. 15, Loi n°89-462 du 6 juillet 1989',
            'titre': 'Préavis de congé — locataire et bailleur',
            'contenu': (
                "Congé du locataire : le délai de préavis est de 3 mois. "
                "Il est réduit à 1 mois dans les zones d'urbanisation continue de plus de 50 000 habitants "
                "où il existe un déséquilibre marqué entre l'offre et la demande de logements (zones tendues), "
                "ainsi que pour certains motifs spéciaux (perte d'emploi, RSA, état de santé, mutation professionnelle). "
                "\nCongé du bailleur : le délai de préavis est de 6 mois avant l'échéance du bail, "
                "que le logement soit ou non en zone tendue. "
                "Le congé doit être donné par lettre recommandée avec AR ou acte d'huissier."
            ),
            'module_concerne': 'preavis',
            'date_entree_vigueur': '2014-03-24',
            'date_abrogation': '',
            'statut': 'En vigueur',
            'source_url': 'https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000047900030',
            'notes': 'Zone tendue : préavis locataire = 1 mois.',
            'legifrance_id': 'LEGIARTI000047900030',
        },
        {
            'id_texte': 'LOI89-ART22-DG',
            'reference': 'Art. 22, Loi n°89-462 du 6 juillet 1989',
            'titre': 'Dépôt de garantie — plafond, restitution et pénalités',
            'contenu': (
                "Plafond : le dépôt de garantie ne peut excéder 1 mois de loyer HC pour un logement nu. "
                "Pour un logement meublé loué en résidence principale (Art. 25-6), il est limité à 2 mois de loyer HC. "
                "\nRestitution : le dépôt doit être restitué dans un délai maximal de 1 mois "
                "si l'état des lieux de sortie est conforme à l'état des lieux d'entrée, "
                "ou de 2 mois si des dégradations sont constatées. "
                "Le délai court à compter de la remise des clés. "
                "\nPénalité de retard : si le délai n'est pas respecté, le montant à restituer "
                "est majoré de 10 % du loyer mensuel HC par mois de retard commencé. "
                "Cette pénalité ne s'applique pas si le locataire n'a pas fourni sa nouvelle adresse."
            ),
            'module_concerne': 'depot_garantie',
            'date_entree_vigueur': '1989-07-06',
            'date_abrogation': '',
            'statut': 'En vigueur',
            'source_url': 'https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000028806696/',
            'notes': '',
            'legifrance_id': 'LEGIARTI000028806696',
        },
        {
            'id_texte': 'LOI89-ART21-QUITTANCE',
            'reference': 'Art. 21, Loi n°89-462 du 6 juillet 1989',
            'titre': 'Quittance de loyer — obligation et contenu',
            'contenu': (
                "Le bailleur est tenu de remettre gratuitement une quittance au locataire qui en fait la demande, "
                "dès lors que ce dernier a payé l'intégralité des sommes dues. "
                "Si le paiement est partiel, le bailleur remet un reçu. "
                "La quittance doit mentionner : le détail des sommes versées par le locataire, "
                "le mois et l'année de la quittance, le nom du locataire, "
                "l'adresse du logement et le détail (loyer HC + provisions sur charges). "
                "L'envoi de la quittance par email est possible si le locataire y a consenti."
            ),
            'module_concerne': 'quittances',
            'date_entree_vigueur': '1989-07-06',
            'date_abrogation': '',
            'statut': 'En vigueur',
            'source_url': 'https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000028806698',
            'notes': '',
            'legifrance_id': 'LEGIARTI000028806698',
        },
        {
            'id_texte': 'LOI89-ART23-CHARGES',
            'reference': 'Art. 23 + Décret n°87-713 du 26 août 1987, Loi n°89-462',
            'titre': 'Charges récupérables — liste limitative et régularisation',
            'contenu': (
                "Seules les charges figurant dans la liste limitative du Décret n°87-713 du 26 août 1987 "
                "peuvent être imputées au locataire. "
                "Le bailleur doit procéder à une régularisation annuelle des charges : "
                "il doit communiquer le décompte des charges au locataire, accompagné des justificatifs, "
                "un mois avant la régularisation. "
                "Pour les logements en copropriété, le bailleur doit également "
                "tenir les pièces justificatives à la disposition du locataire "
                "pendant 6 mois à compter de l'envoi du décompte."
            ),
            'module_concerne': 'charges',
            'date_entree_vigueur': '1989-07-06',
            'date_abrogation': '',
            'statut': 'En vigueur',
            'source_url': 'https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000041587263',
            'notes': "Le décompte doit être envoyé au moins 1 mois avant la régularisation (traçabilité dans l'app : champ date_envoi_decompte).",
            'legifrance_id': 'LEGIARTI000041587263',
        },
        {
            'id_texte': 'ENCADREMENT-LOYERS-ARRETE-PREFECTORAL',
            'reference': 'Arrêté préfectoral — Encadrement des loyers de votre commune',
            'titre': 'Encadrement des loyers — arrêté préfectoral de votre commune',
            'contenu': (
                "Certaines communes en zone tendue sont soumises au dispositif d'encadrement des loyers "
                "(zone tendue + expérimentation Art. 140 loi ELAN). "
                "Un arrêté préfectoral annuel définit les loyers de référence par m², selon : "
                "le nombre de pièces (1P, 2P, 3P, 4P, 5P+), l'année de construction, et le secteur géographique. "
                "Trois niveaux sont définis : loyer de référence (médian), "
                "loyer de référence majoré (+20 %), loyer de référence minoré (-30 %). "
                "Le loyer d'un logement ne peut dépasser le loyer de référence majoré au moment de la mise en location. "
                "Le loyer du bail en cours peut être complété par un complément de loyer exceptionnel "
                "si le logement présente des caractéristiques de localisation ou de confort déterminantes. "
                "L'arrêté est révisé chaque année, à la date qu'il fixe."
            ),
            'module_concerne': 'encadrement',
            'date_entree_vigueur': '',
            'date_abrogation': '',
            'statut': 'En vigueur',
            'source_url': 'https://www.service-public.gouv.fr/particuliers/vosdroits/F1314',
            'notes': "L'arrêté préfectoral détaillé (loyers de référence par secteur/pièces/période) doit être consulté annuellement sur le site de la préfecture du département.",
            'legifrance_id': '',
        },
        {
            'id_texte': 'DECRET-ZONES-TENDUES-2013',
            'reference': 'Décret n°2013-392 du 10 mai 2013 (modifié), abrogé au 1er janvier 2027 par le décret n°2026-831 du 25 août 2026',
            'titre': 'Liste des communes en zone tendue',
            'contenu': (
                "Le 1° de l'annexe de ce décret donne la liste des communes en zone tendue "
                "(décret n°2015-650 du 10 juin 2015, art. 1er ; décret n°2017-1198 du 27 juillet 2017, art. 1er) : préavis réduit notamment. "
                ""
                "La zone tendue implique notamment : "
                "préavis locataire réduit à 1 mois, "
                "le plafond du dépôt dépend du régime (1 mois en vide, 2 mois en meublé), indépendamment de la zone tendue ; aucun dépôt de garantie en bail mobilité ; "
                "application du dispositif d'encadrement des loyers si l'agglomération est également en zone d'expérimentation."
            ),
            'module_concerne': 'preavis',
            'date_entree_vigueur': '2013-05-10',
            'date_abrogation': '',
            'statut': 'En vigueur',
            'source_url': 'https://www.service-public.gouv.fr/particuliers/vosdroits/F1314',
            'notes': 'Tous les biens marqués zone_tendue=1 dans l\'application sont soumis à ces règles.',
            'legifrance_id': 'JORFTEXT000027399823',
        },
    ]

    for t in textes_initiaux:
        existing = fetchone("SELECT id_texte FROM textes_juridiques WHERE id_texte=?", (t['id_texte'],))
        if not existing:
            upsert_texte_juridique(t)
        if t.get('legifrance_id'):

            execute("""UPDATE textes_juridiques
                       SET legifrance_id=?
                       WHERE id_texte=? AND (legifrance_id IS NULL OR legifrance_id='')""",
                    (t['legifrance_id'], t['id_texte']))

