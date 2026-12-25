"""Documentation retirée de la version publique."""
import os
import re
import logging
from datetime import date, datetime
from dateutil.relativedelta import relativedelta
from db.core import get_db_context, connexion_de_lecture, fetchall, fetchone, execute
from db.operations import enregistrer_action, date_depart_fiscale
from db.fin_loyer import (CONTRAT_A_VERIFIER, borner_au_terme, calcul_dernier_jour, conge_bailleur_trop_tard, fiche_du_depart,
                          fin_selon_motif, ligne_du_bail, motif_retenu)
from services.refus_metier import RefusMetier

ETAPES_CONGE = [
    'Accusé de réception du congé envoyé',
    'Pré-état des lieux planifié',
    'État des lieux de sortie réalisé',
    'Relevé des compteurs effectué',
    'Clés remises',
    'Solde de tout compte calculé',
    'Dépôt de garantie restitué',
    'Bien remis en location / annonce publiée',
]

def get_conges_en_cours():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT l.*, b.adresse_complete, b.type_lot, b.zone_tendue, b.regime_location, s.nom_societe,
               CASE
                 WHEN l.date_conge_locataire != '' THEN l.date_conge_locataire
                 ELSE l.date_conge_bailleur
               END AS date_conge,
               CASE
                 WHEN l.date_conge_locataire != '' THEN 'Locataire'
                 ELSE 'Bailleur'
               END AS origine_conge
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE l.statut_locataire = 'Actif'
          AND l.archive = 0
          AND (l.date_conge_bailleur != '' OR l.date_conge_locataire != '')
        ORDER BY date_conge ASC
    """)

def est_preavis_meuble(regime, type_lot=''):
    """Documentation retirée de la version publique."""
    texte = _texte_simple(regime)
    return texte == 'meuble' or texte.startswith('mobilit') or str(type_lot or '').strip() == 'Meublé'

def calculer_date_fin_preavis(date_conge, origine, type_lot, zone_tendue, regime=''):
    """Documentation retirée de la version publique."""
    from dateutil.relativedelta import relativedelta
    from datetime import date as _date
    try:
        d = _date.fromisoformat(date_conge)
    except (ValueError, TypeError):
        return None
    meuble = est_preavis_meuble(regime, type_lot)
    if origine == 'Bailleur':
        mois = 3 if meuble else 6
    else:
        if meuble:
            mois = 1
        elif zone_tendue:
            mois = 1
        else:
            mois = 3
    return (d + relativedelta(months=mois)).isoformat()

def initialiser_checklist_conge(id_locataire):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        existant = conn.execute(
            "SELECT COUNT(*) FROM checklist_conge WHERE id_locataire = ?",
            (id_locataire,)
        ).fetchone()[0]
        if existant == 0:
            for etape in ETAPES_CONGE:
                conn.execute(
                    "INSERT INTO checklist_conge (id_locataire, etape) VALUES (?, ?)",
                    (id_locataire, etape)
                )

def get_checklist_conge(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchall(
        "SELECT * FROM checklist_conge WHERE id_locataire = ? ORDER BY id",
        (id_locataire,)
    )

def toggle_etape_conge(id_etape, fait):
    """Documentation retirée de la version publique."""
    execute("""
        UPDATE checklist_conge
        SET fait = ?, date_fait = CASE WHEN ? = 1 THEN date('now') ELSE '' END,
            origine = 'manuel'
        WHERE id = ?
    """, (fait, fait, id_etape))

def cocher_etape_conge_auto(id_locataire, etape):
    """Documentation retirée de la version publique."""
    if etape not in ETAPES_CONGE:

        return False
    ligne = fetchone(
        "SELECT id, fait FROM checklist_conge WHERE id_locataire = ? AND etape = ?",
        (id_locataire, etape),
    )
    if not ligne or ligne['fait']:

        return False
    execute("""
        UPDATE checklist_conge
        SET fait = 1, date_fait = date('now'), origine = 'auto'
        WHERE id = ?
    """, (ligne['id'],))
    return True

def synchroniser_checklist_edl_sortie(id_locataire):
    """Documentation retirée de la version publique."""
    if cocher_etape_conge_auto(id_locataire, 'État des lieux de sortie réalisé'):
        enregistrer_action(
            'modification', 'checklist_conge', id_locataire,
            "Étape « État des lieux de sortie réalisé » cochée automatiquement "
            "(EDL de sortie validé)",
            est_automatique=1,
        )

def synchroniser_checklist_dg_restitue(id_locataire):
    """Documentation retirée de la version publique."""
    for etape in ('Solde de tout compte calculé', 'Dépôt de garantie restitué'):
        if cocher_etape_conge_auto(id_locataire, etape):
            enregistrer_action(
                'modification', 'checklist_conge', id_locataire,
                f"Étape « {etape} » cochée automatiquement "
                "(restitution du dépôt de garantie enregistrée au statut « Restitué »)",
                est_automatique=1,
            )

NIVEAUX_CONTENTIEUX = {
    1: {'label': 'Relance amiable',        'couleur': 'warning',  'icone': 'bi-envelope'},
    2: {'label': 'Mise en demeure',        'couleur': 'orange',   'icone': 'bi-exclamation-triangle'},
    3: {'label': 'Commandement de payer',  'couleur': 'danger',   'icone': 'bi-file-earmark-x'},
    4: {'label': 'Procédure judiciaire',   'couleur': 'dark',     'icone': 'bi-gavel'},
}

TYPES_ACTION_CONTENTIEUX = [
    'Ouverture du dossier',
    'Relance email envoyée',
    'Relance courrier envoyée',
    'Appel téléphonique',
    'Mise en demeure envoyée (LRAR)',
    'Commandement de payer signifié',
    'Saisine tribunal',
    'Audience',
    'Jugement rendu',
    "Plan d'apurement signé",
    'Paiement partiel reçu',
    'Paiement total reçu',
    'Dossier clos',
]

PALIERS_IMPAYES = {
    1: {'label': 'Relance amiable',                    'couleur': 'warning', 'icone': 'bi-envelope'},
    2: {'label': 'Relance insistante',                  'couleur': 'orange',  'icone': 'bi-envelope-exclamation'},
    3: {'label': 'Mise en demeure',                     'couleur': 'danger',  'icone': 'bi-exclamation-triangle'},
    4: {'label': 'Contentieux (commandement / judiciaire)', 'couleur': 'dark', 'icone': 'bi-gavel'},
}

PALIERS_VALIDATION_EXPLICITE_OBLIGATOIRE = (3, 4)

_CORRESPONDANCE_NIVEAU_ESCALADE_VERS_PALIER = {1: 1, 2: 3, 3: 4, 4: 4}

def ouvrir_contentieux(id_locataire, montant_initial, notes=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        existant = conn.execute(
            "SELECT id_contentieux FROM contentieux WHERE id_locataire = ? AND statut = 'Ouvert'",
            (id_locataire,)
        ).fetchone()
        if existant:
            return existant['id_contentieux']
        conn.execute("""
            INSERT INTO contentieux (id_locataire, montant_initial, montant_actuel, notes)
            VALUES (?, ?, ?, ?)
        """, (id_locataire, montant_initial, montant_initial, notes))
        return conn.execute("SELECT last_insert_rowid()").fetchone()[0]

def get_contentieux_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchone("""
        SELECT * FROM contentieux
        WHERE id_locataire = ? AND statut = 'Ouvert' AND archive = 0
    """, (id_locataire,))

def get_tous_contentieux():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT c.*, l.identite_complete, l.email_contact, l.telephone,
               b.adresse_complete, s.nom_societe
        FROM contentieux c
        JOIN locataires l ON c.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE c.statut = 'Ouvert' AND c.archive = 0
        ORDER BY c.niveau_escalade DESC, c.montant_actuel DESC
    """)

def escalader_contentieux(id_contentieux):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("""
            UPDATE contentieux
            SET niveau_escalade = MIN(niveau_escalade + 1, 4)
            WHERE id_contentieux = ?
        """, (id_contentieux,))

def clore_contentieux(id_contentieux, notes='', motif_cloture=''):
    """Documentation retirée de la version publique."""
    if not (motif_cloture or '').strip():
        return False
    execute("""
        UPDATE contentieux
        SET statut = 'Clos', date_cloture = date('now'), motif_cloture = ?,
            notes = notes || char(10) || '--- Clôture ---' || char(10) || ?
        WHERE id_contentieux = ?
    """, (motif_cloture, notes, id_contentieux))
    return True

def ajouter_action_contentieux(id_contentieux, type_action, description='', montant_recouvre=0, document_joint=''):
    with get_db_context(commit=True) as conn:
        conn.execute("""
            INSERT INTO actions_contentieux
                (id_contentieux, type_action, description, montant_recouvre, document_joint)
            VALUES (?, ?, ?, ?, ?)
        """, (id_contentieux, type_action, description, montant_recouvre, document_joint))
        if montant_recouvre > 0:
            conn.execute("""
                UPDATE contentieux
                SET montant_actuel = MAX(0, montant_actuel - ?)
                WHERE id_contentieux = ?
            """, (montant_recouvre, id_contentieux))

def get_actions_contentieux(id_contentieux):
    return fetchall("""
        SELECT * FROM actions_contentieux
        WHERE id_contentieux = ?
        ORDER BY date_action DESC, id_action DESC
    """, (id_contentieux,))

def get_score_risque_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import sommes_dues_locataire
    with get_db_context() as conn:
        sommes = sommes_dues_locataire(id_locataire, conn=conn)
        total = sommes['nb_flux'] if sommes is not None else 0
        if total == 0:
            return 0
        impayes = sommes['nb_mois']
        nb_contentieux = conn.execute(
            "SELECT COUNT(*) FROM contentieux WHERE id_locataire = ?",
            (id_locataire,)
        ).fetchone()[0]
        ratio_impayes = (impayes / total) * 100
        bonus_contentieux = min(nb_contentieux * 20, 40)
        score = min(100, int(ratio_impayes * 0.6 + bonus_contentieux))
        return score

TYPES_COMMUNICATION_RELANCE = ('Relance email', 'Relance')

def _nb_relances_email(id_locataire):
    """Documentation retirée de la version publique."""
    row = fetchone(
        "SELECT COUNT(*) AS n FROM communications "
        "WHERE id_locataire=? AND type_communication='Relance email'",
        (id_locataire,)
    )
    return row['n'] if row else 0

def compter_relances(id_locataire):
    """Documentation retirée de la version publique."""
    marques = ','.join('?' for _ in TYPES_COMMUNICATION_RELANCE)
    row = fetchone(
        "SELECT COUNT(*) AS n, MAX(NULLIF(substr(date_communication, 1, 10), '')) AS d "
        f"FROM communications WHERE id_locataire=? AND type_communication IN ({marques})",
        (id_locataire,) + TYPES_COMMUNICATION_RELANCE
    )
    return {'nb': (row['n'] if row else 0) or 0,
            'derniere_date': row['d'] if row else None}

def _jjmmaaaa(iso):
    try:
        return datetime.strptime((iso or '')[:10], '%Y-%m-%d').strftime('%d/%m/%Y')
    except ValueError:
        return ''

def _sommes_dues_vides():
    """Documentation retirée de la version publique."""
    from db.loyers import _avec_le_depot
    from db.ventilation_loyers import sommes_dues, ventiler_paiements
    return _avec_le_depot(None, None, None, sommes_dues(ventiler_paiements([], 0), '0000-00'))

def get_palier_impaye(id_locataire):
    """Documentation retirée de la version publique."""
    from db.loyers import sommes_dues_suivies
    relances = compter_relances(id_locataire)
    nb_relances = relances['nb']
    nb_relances_email = _nb_relances_email(id_locataire)
    palier_relance = 1 if nb_relances == 0 else (2 if nb_relances == 1 else 3)

    sommes = sommes_dues_suivies(id_locataire) or _sommes_dues_vides()
    nb_mois = sommes['nb_mois']
    palier_recurrence = 1 if nb_mois <= 1 else (2 if nb_mois == 2 else 3)

    contentieux = fetchone(
        "SELECT niveau_escalade FROM contentieux "
        "WHERE id_locataire = ? AND statut = 'Ouvert' AND archive = 0",
        (id_locataire,)
    )
    contentieux_ouvert = contentieux is not None
    niveau_escalade = contentieux['niveau_escalade'] if contentieux else None
    palier_contentieux = (
        _CORRESPONDANCE_NIVEAU_ESCALADE_VERS_PALIER.get(niveau_escalade, 1)
        if contentieux_ouvert else 1
    )

    palier = max(palier_relance, palier_recurrence, palier_contentieux)
    infos = PALIERS_IMPAYES.get(palier, PALIERS_IMPAYES[1])

    depuis = ''
    plus_ancien = sommes['plus_ancien']
    if plus_ancien == 'ouverture':
        depuis = 'arriéré antérieur'
    elif plus_ancien:
        depuis = f"{plus_ancien[5:7]}/{plus_ancien[:4]}" if len(plus_ancien) >= 7 else plus_ancien
    if contentieux_ouvert and palier == palier_contentieux and palier_contentieux > max(palier_relance, palier_recurrence):
        motif = f"Dossier contentieux ouvert (niveau {niveau_escalade})"
    elif palier == palier_recurrence and palier_recurrence > palier_relance and nb_mois >= 2:
        motif = (f"{nb_mois} mois impayés depuis {depuis} : défaut répété" if nb_mois >= 3
                 else f"{nb_mois} mois impayés depuis {depuis}")
    elif nb_relances > 0:
        d = _jjmmaaaa(relances['derniere_date'])
        pluriel = 's' if nb_relances > 1 else ''
        motif = (f"{nb_relances} relance{pluriel} déjà faite{pluriel}"
                 + (f", dernière le {d}" if d else ""))
    elif nb_mois == 0 and sommes['arriere_ouverture'] > 0:
        motif = "Arriéré antérieur, aucune relance faite"
    elif nb_mois == 0 and sommes['total_du'] > 0 and (sommes['regularisation'] or {}).get('montant', 0) > 0:
        motif = "Régularisation des charges due, aucune relance faite"
    elif nb_mois == 0 and sommes['total_restitution'] > 0:
        motif = "Somme à restituer, aucune relance faite"
    else:
        motif = ("Aucune somme due, aucune relance faite" if nb_mois == 0 else
                 ("1 mois impayé, aucune relance faite" if nb_mois == 1 else "Aucune relance faite"))

    return {
        'palier': palier,
        'label': infos['label'],
        'couleur': infos['couleur'],
        'icone': infos['icone'],
        'motif': motif,
        'nb_relances': nb_relances,
        'nb_relances_email': nb_relances_email,
        'nb_mois_impayes': nb_mois,
        'depuis': depuis,
        'contentieux_ouvert': contentieux_ouvert,
        'niveau_escalade': niveau_escalade,
    }

def get_montant_du_et_detail(id_locataire):
    """Documentation retirée de la version publique."""
    from db.loyers import sommes_dues_suivies, lignes_flux_impayes
    sommes = sommes_dues_suivies(id_locataire) or _sommes_dues_vides()
    return {
        'montant_total_centimes': sommes['total_du'],
        'flux_impayes': lignes_flux_impayes(sommes),
        'sommes': sommes,
    }

TYPES_ENTRETIEN = [
    {'type': 'Chaudière / Chauffage',    'periodicite': 12,  'obligatoire': True,
     'texte_legal': 'Décret n°2009-649 du 9 juin 2009 — Entretien annuel obligatoire'},
    {'type': 'Ramonage cheminée',         'periodicite': 12,  'obligatoire': True,
     'texte_legal': 'Règlement sanitaire départemental — 1 à 2 fois par an'},
    {'type': 'Détecteur de fumée (DAAF)', 'periodicite': 12,  'obligatoire': True,
     'texte_legal': 'Loi Morange n°2010-238 — Vérification annuelle'},
    {'type': 'VMC (ventilation)',          'periodicite': 12,  'obligatoire': False,
     'texte_legal': 'Recommandation — nettoyage annuel'},
    {'type': 'Chauffe-eau / Cumulus',     'periodicite': 24,  'obligatoire': False,
     'texte_legal': 'Recommandation — détartrage tous les 2 ans'},
    {'type': 'Ravalement façade',         'periodicite': 120, 'obligatoire': False,
     'texte_legal': "Code de la construction, art. L126-2 — tous les 10 ans sur injonction de la mairie (Paris et communes listées)"},
    {'type': 'Contrôle électrique',       'periodicite': 72,  'obligatoire': True,
     'texte_legal': 'Décret n°2016-1105 du 11 août 2016 — installation de plus de 15 ans : état valable 6 ans pour location'},
    {'type': 'Contrôle gaz',              'periodicite': 72,  'obligatoire': True,
     'texte_legal': 'Décret n°2016-1104 du 11 août 2016 — installation de plus de 15 ans : état valable 6 ans pour location'},
    {'type': 'DPE (Diagnostic)',           'periodicite': 120, 'obligatoire': True,
     'texte_legal': 'Validité 10 ans — Obligatoire pour location'},
    {'type': 'Assurance PNO',             'periodicite': 12,  'obligatoire': True,
     'texte_legal': 'Loi Alur — Assurance propriétaire non occupant'},
    {'type': 'Autre',                     'periodicite': 12,  'obligatoire': False,
     'texte_legal': ''},
]

_ENTRETIEN_COLS = {'type_entretien', 'periodicite_mois', 'date_derniere',
                   'date_prochaine', 'prestataire', 'cout_estime', 'responsable', 'notes'}

DELAIS_RELANCE = {
    0: 0,
    1: 8,
    2: 15,
}

PIECES_TYPE_EDL = {
    'Entrée / Couloir':   ['Sol', 'Murs', 'Plafond', "Porte d'entrée", 'Serrure',
                           'Interphone/Digicode', 'Éclairage', 'Prises électriques', 'Interrupteurs'],
    'Séjour / Salon':     ['Sol', 'Murs', 'Plafond', 'Fenêtres', 'Volets/Stores',
                           'Éclairage', 'Prises électriques', 'Interrupteurs', 'Radiateur/Chauffage'],
    'Cuisine':            ['Sol', 'Murs', 'Plafond', 'Fenêtre', 'Évier', 'Robinetterie',
                           'Plaques de cuisson', 'Four', 'Hotte', 'Réfrigérateur',
                           'Placards', 'Plan de travail', 'Prises électriques'],
    'Chambre 1':          ['Sol', 'Murs', 'Plafond', 'Fenêtre', 'Volets/Stores',
                           'Éclairage', 'Prises électriques', 'Interrupteurs',
                           'Placard/Rangement', 'Radiateur/Chauffage'],
    'Chambre 2':          ['Sol', 'Murs', 'Plafond', 'Fenêtre', 'Volets/Stores',
                           'Éclairage', 'Prises électriques', 'Interrupteurs',
                           'Placard/Rangement', 'Radiateur/Chauffage'],
    'Salle de bain':      ['Sol', 'Murs', 'Plafond', 'Baignoire/Douche', 'Lavabo',
                           'Robinetterie', 'WC', 'Miroir', 'VMC/Aération',
                           'Sèche-serviettes', 'Éclairage', 'Prises électriques'],
    'WC séparé':          ['Sol', 'Murs', 'Plafond', "Cuvette", "Chasse d'eau",
                           'Lave-mains', 'Éclairage'],
    'Balcon / Terrasse':  ['Sol', 'Garde-corps', 'Éclairage extérieur'],
    'Cave / Parking':     ['Porte/Serrure', 'Éclairage', 'État général'],
}

ETATS_ELEMENT = ['Neuf', 'Bon', 'Usure normale', 'Dégradé', 'Hors service']

def ajouter_entretien_bien(id_bien, type_entretien, periodicite_mois=12,
                            date_derniere='', prestataire='', cout_estime=0,
                            responsable='Propriétaire', notes=''):
    """Documentation retirée de la version publique."""
    from dateutil.relativedelta import relativedelta
    from datetime import date as _date
    date_prochaine = ''
    if date_derniere:
        try:
            d = _date.fromisoformat(date_derniere)
            date_prochaine = (d + relativedelta(months=int(periodicite_mois))).isoformat()
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (db/gestion.py:ajouter_entretien_bien) — dette 12d", exc_info=True)
            pass
    with get_db_context(commit=True) as conn:
        conn.execute("""
            INSERT INTO entretien_bien
                (id_bien, type_entretien, periodicite_mois, date_derniere,
                 date_prochaine, prestataire, cout_estime, responsable, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (id_bien, type_entretien, periodicite_mois, date_derniere,
              date_prochaine, prestataire, cout_estime, responsable, notes))

def get_entretiens_bien(id_bien):
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT * FROM entretien_bien
        WHERE id_bien = ? AND actif = 1
        ORDER BY date_prochaine ASC
    """, (id_bien,))

def get_entretien(id_entretien):
    return fetchone("SELECT * FROM entretien_bien WHERE id_entretien = ?", (id_entretien,))

def modifier_entretien_bien(id_entretien, **kwargs):
    """Documentation retirée de la version publique."""
    ent = fetchone("SELECT * FROM entretien_bien WHERE id_entretien = ?", (id_entretien,))
    if not ent:
        return

    safe_kwargs = {k: v for k, v in kwargs.items() if k in _ENTRETIEN_COLS}
    date_derniere = safe_kwargs.get('date_derniere', ent['date_derniere'])
    periodicite   = safe_kwargs.get('periodicite_mois', ent['periodicite_mois'])
    date_prochaine = ''
    if date_derniere:
        from dateutil.relativedelta import relativedelta
        from datetime import date as _date
        try:
            d = _date.fromisoformat(date_derniere)
            date_prochaine = (d + relativedelta(months=int(periodicite))).isoformat()
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (db/gestion.py:modifier_entretien_bien) — dette 12d", exc_info=True)
            pass
    safe_kwargs['date_prochaine'] = date_prochaine
    sets = ', '.join(f"{k} = ?" for k in safe_kwargs)
    vals = list(safe_kwargs.values()) + [id_entretien]
    execute(f"UPDATE entretien_bien SET {sets} WHERE id_entretien = ?", vals)

def supprimer_entretien_bien(id_entretien):
    """Documentation retirée de la version publique."""
    execute("UPDATE entretien_bien SET actif = 0 WHERE id_entretien = ?", (id_entretien,))

def marquer_entretien_fait(id_entretien, date_fait=''):
    """Documentation retirée de la version publique."""
    from dateutil.relativedelta import relativedelta
    from datetime import date as _date
    if not date_fait:
        date_fait = _date.today().isoformat()
    ent = fetchone("SELECT * FROM entretien_bien WHERE id_entretien = ?", (id_entretien,))
    if not ent:
        return
    try:
        d = _date.fromisoformat(date_fait)
        date_prochaine = (d + relativedelta(months=int(ent['periodicite_mois']))).isoformat()
    except Exception:
        date_prochaine = ''
    execute("""
        UPDATE entretien_bien
        SET date_derniere = ?, date_prochaine = ?
        WHERE id_entretien = ?
    """, (date_fait, date_prochaine, id_entretien))

def get_entretiens_en_retard(id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        return fetchall("""
            SELECT e.*, b.adresse_complete, b.id_societe, s.nom_societe
            FROM entretien_bien e
            JOIN biens b ON e.id_bien = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE e.actif = 1
              AND e.date_prochaine != ''
              AND e.date_prochaine <= date('now', '+30 days')
              AND b.id_societe = ?
            ORDER BY e.date_prochaine ASC
        """, (id_societe,))
    return fetchall("""
        SELECT e.*, b.adresse_complete, b.id_societe, s.nom_societe
        FROM entretien_bien e
        JOIN biens b ON e.id_bien = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE e.actif = 1
          AND e.date_prochaine != ''
          AND e.date_prochaine <= date('now', '+30 days')
        ORDER BY e.date_prochaine ASC
    """)

def get_nb_entretiens_en_retard():
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        r = conn.execute("""
            SELECT COUNT(*) FROM entretien_bien
            WHERE actif = 1 AND date_prochaine != '' AND date_prochaine < date('now')
        """).fetchone()
    return r[0]

NATURES_SINISTRE = [
    'Dégât des eaux', 'Incendie', 'Vol / Cambriolage', 'Bris de glace',
    'Catastrophe naturelle', 'Vandalisme', 'Dommages électriques', 'Autre',
]

STATUTS_SINISTRE = ['Déclaré', 'En cours', 'Clôturé', 'Refusé']

def get_sinistres(id_bien=None):
    q = """
        SELECT s.*, b.adresse_complete, b.id_societe
        FROM sinistres s LEFT JOIN biens b ON s.id_bien=b.id_bien
    """
    if id_bien:
        return fetchall(q + " WHERE s.id_bien=? AND s.archive=0 ORDER BY s.date_sinistre DESC", (id_bien,))
    return fetchall(q + " WHERE s.archive=0 ORDER BY s.date_sinistre DESC")

def get_sinistre(id_sinistre):
    return fetchone("""
        SELECT s.*, b.adresse_complete, b.id_societe
        FROM sinistres s LEFT JOIN biens b ON s.id_bien=b.id_bien
        WHERE s.id_sinistre=?
    """, (id_sinistre,))

def get_sinistres_stats():
    with get_db_context() as conn:
        total       = conn.execute("SELECT COUNT(*) FROM sinistres").fetchone()[0]
        en_cours    = conn.execute("SELECT COUNT(*) FROM sinistres WHERE statut IN ('Déclaré','En cours')").fetchone()[0]
        indemnise   = conn.execute("SELECT COALESCE(SUM(montant_indemnise),0) FROM sinistres WHERE statut='Clôturé'").fetchone()[0]
    return {'total': total, 'en_cours': en_cours, 'indemnise': indemnise}

METIERS_ARTISAN = [
    'Plombier', 'Électricien', 'Maçon', 'Peintre', 'Menuisier', 'Serrurier',
    'Couvreur', 'Carreleur', 'Chauffagiste', 'Vitrerie', 'Nettoyage',
    'Architecte', 'Diagnostiqueur', 'Autre',
]

def get_artisans(metier=None):
    if metier:
        return fetchall(
            "SELECT * FROM artisans WHERE archive=0 AND metier=? ORDER BY note_perso DESC, nom",
            (metier,))
    return fetchall("SELECT * FROM artisans WHERE archive=0 ORDER BY metier, note_perso DESC, nom")

def get_artisan(id_artisan):
    return fetchone("SELECT * FROM artisans WHERE id_artisan=?", (id_artisan,))

def get_metiers_artisans():
    rows = fetchall("SELECT DISTINCT metier FROM artisans WHERE metier != '' ORDER BY metier")
    return [r['metier'] for r in rows]

def increment_intervention_artisan(id_artisan):
    """Documentation retirée de la version publique."""
    today = date.today().isoformat()
    with get_db_context(commit=True) as conn:
        conn.execute("""UPDATE artisans SET
            nb_interventions = nb_interventions + 1,
            derniere_intervention = ?
            WHERE id_artisan=?""", (today, id_artisan))

_STATUTS_BAUX_EQUIVALENTS = {
    'Signé': ('Signé', 'Signe', 'Actif', 'En cours'),
    'Importé': ('Importé', 'Importe'),
    'Brouillon': ('Brouillon',),
    'Remplacé': ('Remplacé', 'Remplace', 'Renouvelé', 'Renouvele'),
    'Expiré': ('Expiré', 'Expire'),
}

def _canoniser_statut_bail(statut):
    statut = (statut or '').strip()
    for statut_canonique, valeurs in _STATUTS_BAUX_EQUIVALENTS.items():
        if statut in valeurs:
            return statut_canonique
    return statut

def get_baux_tous(statut=None):
    """Documentation retirée de la version publique."""
    base = """
        SELECT b.*, l.identite_complete, l.id_bien_affecte,
               bi.adresse_complete,
               CASE b.statut
                   WHEN 'Signé'    THEN 1
                   WHEN 'Signe'    THEN 1
                   WHEN 'Actif'    THEN 1
                   WHEN 'En cours' THEN 1
                   WHEN 'Importé'  THEN 2
                   WHEN 'Importe'  THEN 2
                   WHEN 'Brouillon'THEN 3
                   WHEN 'Remplacé' THEN 4
                   WHEN 'Remplace' THEN 4
                   WHEN 'Renouvelé'THEN 4
                   WHEN 'Renouvele'THEN 4
                   WHEN 'Expiré'   THEN 5
                   WHEN 'Expire'   THEN 5
                   ELSE 6
               END AS ordre_statut
        FROM baux b
        LEFT JOIN locataires l  ON b.id_locataire = l.id_locataire
        LEFT JOIN biens      bi ON l.id_bien_affecte = bi.id_bien
    """
    if statut:
        statuts = _STATUTS_BAUX_EQUIVALENTS.get(
            _canoniser_statut_bail(statut),
            (statut,),
        )
        placeholders = ",".join("?" for _ in statuts)
        return fetchall(
            base + f" WHERE b.statut IN ({placeholders}) ORDER BY ordre_statut, l.identite_complete",
            statuts,
        )
    return fetchall(base + " ORDER BY ordre_statut, l.identite_complete, b.version DESC")

def get_stats_baux():
    """Documentation retirée de la version publique."""
    rows = fetchall("SELECT statut, COUNT(*) as nb FROM baux GROUP BY statut")
    stats = {}
    for r in rows:
        statut = _canoniser_statut_bail(r['statut'])
        stats[statut] = stats.get(statut, 0) + r['nb']
    return stats

STATUTS_BAIL_OFFICIEL = ("Sign\u00e9", "Signe", "Import\u00e9", "Importe", "En cours", "Actif")

def _date_bail_ouverte(valeur, borne):
    valeur = (valeur or "").strip()[:10]
    if not valeur:
        return date.min if borne == "debut" else date.max
    try:
        return date.fromisoformat(valeur)
    except (TypeError, ValueError):
        return date.min if borne == "debut" else date.max

def _baux_se_chevauchent(debut_a, fin_a, debut_b, fin_b):
    debut_a = _date_bail_ouverte(debut_a, "debut")
    fin_a = _date_bail_ouverte(fin_a, "fin")
    debut_b = _date_bail_ouverte(debut_b, "debut")
    fin_b = _date_bail_ouverte(fin_b, "fin")
    return debut_a <= fin_b and debut_b <= fin_a

def _verifier_absence_bail_officiel_chevauchant(
    conn,
    id_locataire,
    date_debut,
    date_fin,
    id_bail_exclu=None,
    ignorer_auto_generes=False,
):
    if not id_locataire:
        return
    placeholders = ",".join("?" for _ in STATUTS_BAIL_OFFICIEL)
    params = [id_locataire, *STATUTS_BAIL_OFFICIEL]
    condition_exclu = ""
    if id_bail_exclu is not None:
        condition_exclu = " AND id_bail != ?"
        params.append(id_bail_exclu)
    condition_auto = " AND COALESCE(genere_app, 0) != 1" if ignorer_auto_generes else ""
    rows = conn.execute(
        f"""SELECT id_bail, date_debut, date_fin, statut
              FROM baux
             WHERE id_locataire = ?
               AND statut IN ({placeholders})
               {condition_exclu}
               {condition_auto}""",
        params,
    ).fetchall()
    for row in rows:
        if _baux_se_chevauchent(date_debut, date_fin, row["date_debut"], row["date_fin"]):
            raise RefusMetier(
                "Un bail officiel couvre déjà cette période pour ce locataire. "
                "Archivez ou renouvelez le bail existant avant d'en valider un autre."
            )

def verifier_periode_libre_pour_import(id_locataire, date_debut, date_fin):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        _verifier_absence_bail_officiel_chevauchant(conn, id_locataire, date_debut, date_fin, ignorer_auto_generes=True)

def get_baux_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT * FROM baux
        WHERE id_locataire = ?
        ORDER BY version DESC, id_bail DESC
    """, (id_locataire,))

def get_bail(id_bail):
    return fetchone("SELECT * FROM baux WHERE id_bail=?", (id_bail,))

def get_bail_actif(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchone("""
        SELECT * FROM baux
        WHERE id_locataire=? AND statut IN ('Brouillon','Signé','Importé')
        ORDER BY version DESC, id_bail DESC
        LIMIT 1
    """, (id_locataire,))

def get_dernier_bail_conclu(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchone("""
        SELECT * FROM baux
        WHERE id_locataire=? AND COALESCE(statut, '') != 'Brouillon'
        ORDER BY version DESC, id_bail DESC
        LIMIT 1
    """, (id_locataire,))

def get_prochaine_version(id_locataire):
    """Documentation retirée de la version publique."""
    row = fetchone(
        "SELECT MAX(version) as v FROM baux WHERE id_locataire=?",
        (id_locataire,)
    )
    return (row['v'] or 0) + 1

def _indice_bail_deduit(conn, id_locataire, regime=''):
    """Documentation retirée de la version publique."""
    from db.deduction_loi import famille_regime, COMMERCIAL, indice_revision_deduit
    ligne = conn.execute(
        "SELECT b.regime_location AS regime, b.type_lot AS type_lot, l.indice_type_commercial AS choisi "
        "FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte WHERE l.id_locataire = ?",
        (id_locataire,)).fetchone()
    regime = (regime or '').strip() or (ligne['regime'] if ligne else '')
    if famille_regime(regime) == COMMERCIAL:
        return (ligne['choisi'] if ligne else '') or ''
    return indice_revision_deduit(regime, ligne['type_lot'] if ligne else None)

def creer_bail_record(id_locataire, type_bail='Nouveau',
                      date_debut='', date_fin='', genere_app=1):
    """Documentation retirée de la version publique."""
    version    = get_prochaine_version(id_locataire)
    today      = date.today().isoformat()
    with get_db_context(commit=True) as conn:
        cur        = conn.execute("""
            INSERT INTO baux
                (id_locataire, version, type_bail, statut,
                 date_generation, date_debut, date_fin, genere_app, indice_revision_applicable)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (id_locataire, version, type_bail, 'Brouillon',
              today, date_debut, date_fin, genere_app, _indice_bail_deduit(conn, id_locataire)))
        new_id = cur.lastrowid
    return new_id

def archiver_bail(id_bail):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("UPDATE baux SET statut='Remplacé' WHERE id_bail=?", (id_bail,))

def attacher_fichier_bail(id_bail, chemin_fichier):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute(
            "UPDATE baux SET chemin_fichier=? WHERE id_bail=?",
            (chemin_fichier, id_bail)
        )

def marquer_bail_signe(id_bail, date_signature=''):
    """Documentation retirée de la version publique."""
    if not date_signature:
        date_signature = date.today().isoformat()
    with get_db_context(commit=True) as conn:
        bail = conn.execute(
            "SELECT id_locataire, date_debut, date_fin, type_bail FROM baux WHERE id_bail=?",
            (id_bail,),
        ).fetchone()
        if not bail:
            return []
        _verifier_absence_bail_officiel_chevauchant(
            conn,
            bail["id_locataire"],
            bail["date_debut"],
            bail["date_fin"],
            id_bail_exclu=id_bail,
        )
        conn.execute(
            "UPDATE baux SET statut='Signé', date_signature=? WHERE id_bail=?",
            (date_signature, id_bail)
        )
        if bail["type_bail"] != 'Renouvellement':
            return []

        from db.loyer_du_bail import appliquer_renouvellements_echus
        return appliquer_renouvellements_echus(conn)

def importer_bail_ancien(id_locataire, date_debut, date_fin,
                         date_signature, notes='', chemin_fichier=''):
    """Documentation retirée de la version publique."""
    version = get_prochaine_version(id_locataire)
    with get_db_context(commit=True) as conn:
        _verifier_absence_bail_officiel_chevauchant(
            conn,
            id_locataire,
            date_debut,
            date_fin,
            ignorer_auto_generes=True,
        )
        cur = conn.execute("""
            INSERT INTO baux
                (id_locataire, version, type_bail, statut,
                 date_generation, date_debut, date_fin,
                 date_signature, notes, genere_app, chemin_fichier, indice_revision_applicable)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (id_locataire, version, 'Importé', 'Importé',
              date.today().isoformat(), date_debut, date_fin,
              date_signature, notes, 0, chemin_fichier, _indice_bail_deduit(conn, id_locataire)))
        new_id = cur.lastrowid

        if not chemin_fichier:
            doc_bail = conn.execute("""
                SELECT chemin_fichier FROM documents_locataire
                WHERE id_locataire=? AND categorie='bail' AND archive=0
                ORDER BY date_ajout DESC LIMIT 1
            """, (id_locataire,)).fetchone()
            if doc_bail and doc_bail['chemin_fichier']:
                conn.execute(
                    "UPDATE baux SET chemin_fichier=? WHERE id_bail=?",
                    (doc_bail['chemin_fichier'], new_id)
                )

        auto_parasites = conn.execute("""
            SELECT id_bail FROM baux
            WHERE id_locataire=? AND genere_app=1
              AND statut IN ('Signé','Brouillon')
              AND NOT (type_bail='Renouvellement' AND statut='Signé' AND COALESCE(date_generation,'') != '')
              AND id_bail != ?
        """, (id_locataire, new_id)).fetchall()
        nb_remplaces = 0
        for row in auto_parasites:
            conn.execute(
                "UPDATE baux SET statut='Remplacé' WHERE id_bail=?",
                (row['id_bail'],)
            )
            nb_remplaces += 1

    return new_id, nb_remplaces

def creer_bail_depuis_locataire(id_locataire, date_debut, date_fin,
                                loyer_hc_bail=0, charges_bail=0,
                                depot_garantie_bail=0, regime_location=''):
    """Documentation retirée de la version publique."""
    if not date_debut or not date_fin:
        return None
    with get_db_context(commit=True) as conn:

        existant = conn.execute("""
            SELECT id_bail FROM baux
            WHERE id_locataire=? AND statut IN ('Signé','Brouillon','Importé')
            LIMIT 1
        """, (id_locataire,)).fetchone()
        if existant:
            return None
        version = (conn.execute(
            "SELECT COALESCE(MAX(version),0)+1 AS v FROM baux WHERE id_locataire=?",
            (id_locataire,)
        ).fetchone()['v'])
        today = date.today().isoformat()
        cur = conn.execute("""
            INSERT INTO baux
                (id_locataire, version, type_bail, statut,
                 date_generation, date_debut, date_fin,
                 date_signature, genere_app,
                 loyer_hc_bail, charges_bail, depot_garantie_bail, regime_location)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (id_locataire, version, 'Nouveau', 'Signé',
              today, date_debut, date_fin,
              date_debut, 1,
              loyer_hc_bail, charges_bail, depot_garantie_bail, regime_location))
        return cur.lastrowid

def supprimer_bail(id_bail):
    with get_db_context(commit=True) as conn:
        conn.execute("DELETE FROM baux WHERE id_bail=?", (id_bail,))

TYPES_COMMUNICATION = ['Email', 'Courrier', 'SMS', 'Appel', 'Relance', 'Quittance', 'Note']

STATUTS_COMMUNICATION = ['Envoyé', 'Reçu', 'En attente', 'Annulé']

def get_communications(id_locataire=None, limit=200):
    with get_db_context() as conn:
        if id_locataire:
            rows = conn.execute("""
                SELECT c.*, l.identite_complete
                FROM communications c
                LEFT JOIN locataires l ON c.id_locataire = l.id_locataire
                WHERE c.id_locataire = ?
                ORDER BY c.date_communication DESC, c.id_communication DESC
                LIMIT ?
            """, (id_locataire, limit)).fetchall()
        else:
            rows = conn.execute("""
                SELECT c.*, l.identite_complete, b.adresse_complete
                FROM communications c
                LEFT JOIN locataires l ON c.id_locataire = l.id_locataire
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                ORDER BY c.date_communication DESC, c.id_communication DESC
                LIMIT ?
            """, (limit,)).fetchall()
    return [dict(r) for r in rows]

def get_communication(id_communication):
    with get_db_context() as conn:
        row = conn.execute("""
            SELECT c.*, l.identite_complete, b.adresse_complete
            FROM communications c
            LEFT JOIN locataires l ON c.id_locataire = l.id_locataire
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE c.id_communication = ?
        """, (id_communication,)).fetchone()
    return dict(row) if row else None

def ajouter_communication(id_locataire, type_communication, objet, contenu,
                           date_communication, destinataire='', envoye_par='',
                           id_flux='', statut='Envoyé', code_document='', periode=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        cur = conn.execute("""
            INSERT INTO communications
                (id_locataire, date_communication, type_communication, objet,
                 contenu, destinataire, envoye_par, id_flux, statut, code_document, periode)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (id_locataire, date_communication, type_communication, objet,
              contenu, destinataire, envoye_par, id_flux, statut, code_document, periode))
        new_id = cur.lastrowid
    return new_id

def repere_remise(t):
    """Documentation retirée de la version publique."""
    return t['document_paiement']['code'], t.get('mois_facturation', '')

def _objet_ancien_normalise(objet):
    """Documentation retirée de la version publique."""
    return (objet or '').replace('Recu de paiement', 'Reçu de paiement')

def remise_vaut_pour(ligne, t, objet_courant):
    """Documentation retirée de la version publique."""
    code_ligne = ligne.get('code_document') or ''
    if code_ligne:
        return (code_ligne, ligne.get('periode') or '') == repere_remise(t)
    return _objet_ancien_normalise(ligne['objet']) == _objet_ancien_normalise(objet_courant)

_PERIODE_REMISE = re.compile(r'[0-9]{4}-(?:0[1-9]|1[0-2])|[1-4]T[0-9]{2}')

def get_remises_periode(id_locataire, periode):
    """Documentation retirée de la version publique."""
    if not isinstance(periode, str) or not _PERIODE_REMISE.fullmatch(periode):
        raise ValueError(f"période illisible : {periode!r} (attendu AAAA-MM ou 1T26)")
    lignes = fetchall(
        "SELECT id_communication, type_communication, code_document, periode, date_communication, objet, contenu, "
        "envoye_par, id_flux FROM communications WHERE id_locataire = ? AND periode = ? AND code_document <> '' "
        "ORDER BY date_communication, id_communication", (id_locataire, periode))
    return [{'id_communication': l['id_communication'], 'type_communication': l['type_communication'],
             'code_document': l['code_document'], 'periode': l['periode'], 'date': l['date_communication'],
             'objet': l['objet'], 'contenu': l['contenu'], 'envoye_par': l['envoye_par'], 'id_flux': l['id_flux']}
            for l in lignes]

def supprimer_communication(id_communication):
    with get_db_context(commit=True) as conn:
        conn.execute("DELETE FROM communications WHERE id_communication=?", (id_communication,))

def get_stats_communications():
    with get_db_context() as conn:
        row = conn.execute("""
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN type_communication='Email'    THEN 1 ELSE 0 END), 0) AS emails,
                COALESCE(SUM(CASE WHEN type_communication='Courrier' THEN 1 ELSE 0 END), 0) AS courriers,
                COALESCE(SUM(CASE WHEN type_communication='Relance'  THEN 1 ELSE 0 END), 0) AS relances
            FROM communications
        """).fetchone()
    return dict(row) if row else {}

_MOTS_SOCIETE_CIVILE = frozenset(('sci', 'sc'))
_MARQUEURS_PERSONNE_MORALE = frozenset((
    'sci', 'sc', 'sarl', 'sas', 'sasu', 'eurl', 'sa', 'snc', 'scpi', 'scm', 'selarl', 'sccv',
    'sca', 'scs', 'scea', 'gfa', 'gff', 'gfr', 'gaec', 'societe', 'association', 'fondation'))

def _aujourdhui_reconduction():
    """Documentation retirée de la version publique."""
    from db import revision_irl
    return revision_irl.aujourdhui()

def _texte_simple(valeur):
    """Documentation retirée de la version publique."""
    import unicodedata
    texte = unicodedata.normalize('NFKD', str(valeur or '')).encode('ascii', 'ignore').decode('ascii').lower()
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', texte.replace('.', '')).split())

def est_bailleur_personne_morale(forme_juridique):
    """Documentation retirée de la version publique."""
    texte = _texte_simple(forme_juridique)
    mots = set(texte.split())
    familiale = bool(re.search(r'\bfamili(al|ale|ales|aux)\b', texte)) or 'de famille' in texte
    civile = bool(_MOTS_SOCIETE_CIVILE & mots) or {'societe', 'civile'} <= mots
    if familiale and civile:
        return False
    return bool(_MARQUEURS_PERSONNE_MORALE & mots)

def _fr(jour):
    return jour.strftime('%d/%m/%Y')

def duree_reconduction_tacite(regime, forme_juridique='', date_entree=None, date_expiration=None):
    """Documentation retirée de la version publique."""
    texte = _texte_simple(regime) or 'vide'
    if texte.startswith('mobilit'):
        return None, ("Reconduction tacite impossible : un bail mobilité (loi ELAN, art. 25-12 et suivants de la loi 89-462) "
                      "n'est ni renouvelable ni reconductible. Pour continuer, signez un nouveau contrat.")
    if texte == 'meuble':
        try:
            d_ent = date.fromisoformat(str(date_entree)[:10])
            d_exp = date.fromisoformat(str(date_expiration)[:10])
        except (ValueError, TypeError):
            d_ent = d_exp = None
        if d_ent and d_exp and d_ent < d_exp < d_ent + relativedelta(years=1) - relativedelta(days=1):
            return None, (f"Reconduction tacite impossible : ce bail meublé dure moins d'un an (du {_fr(d_ent)} au {_fr(d_exp)}). "
                          "Un bail étudiant de 9 mois n'est pas reconductible (art. 25-7 de la loi 89-462). "
                          "S'il ne s'agit pas d'un bail étudiant, corrigez la date d'expiration dans la fiche du locataire.")
        return 1, ''
    from db.revision_irl import est_regime_commercial
    if est_regime_commercial(regime):
        return None, ("Reconduction tacite sans objet : un bail commercial non résilié se poursuit par tacite prolongation "
                      "(C. com. art. L145-9) ; un bail dérogatoire maintenu devient commercial (art. L145-5) : "
                      "rien à reconduire ici.")
    return (6 if est_bailleur_personne_morale(forme_juridique) else 3), ''

COURT_POINT = {
    'reconduction_a_enregistrer': 'Reconduction à enregistrer', 'sci_familiale': 'SCI familiale ?',
    'tacite_prolongation_commerciale': 'Tacite prolongation', 'conge_bailleur_tardif': 'Congé tardif',
    'fin_preavis_passee': 'Préavis passé', 'conge_commercial': 'Congé commercial',
    'conge_illisible': 'Congé illisible', 'conge_sans_echeance': 'Congé sans échéance',
    'bail_precaire_termine': 'Bail précaire terminé',
}

POINT_SCI_FAMILIALE = ("SCI familiale ? (parents et alliés jusqu'au 4e degré) : 3 ans, sinon 6 ans")

def _iso_ou_vide(valeur):
    """Documentation retirée de la version publique."""
    try:
        return date.fromisoformat(str(valeur or '').strip()[:10]).isoformat()
    except ValueError:
        return ''

def _est_precaire(regime):
    return _texte_simple(regime) == 'precaire'

def forme_sci_ambigue(forme_juridique):
    """Documentation retirée de la version publique."""
    return _texte_simple(forme_juridique) == 'sci'

def point_sci_familiale(forme_juridique, id_societe='', duree=None):
    """Documentation retirée de la version publique."""
    if duree not in (3, 6) or not forme_sci_ambigue(forme_juridique):
        return None
    return {'code': 'sci_familiale', 'texte': POINT_SCI_FAMILIALE, 'court': COURT_POINT['sci_familiale'],
            'cible': 'fiche_societe',
            'id_societe': id_societe or ''}

def point_reconduction(nouvelle_expiration):
    """Documentation retirée de la version publique."""
    return f"Reconduction à enregistrer (nouvelle échéance : {_fr(date.fromisoformat(nouvelle_expiration))})"

def contexte_bail_locataire(loc):
    """Documentation retirée de la version publique."""
    quitte = str(loc.get('logement_au_depart') or '').split('|')
    if len(quitte) == 3:
        regime, type_lot, zone = quitte
        return dict(contexte_bail_locataire(dict(loc, logement_au_depart='')), regime=regime, type_lot=type_lot, zone_tendue=zone == '1')
    if 'bail_regime' in loc.keys():
        return {'regime': loc['bail_regime'] or 'Vide', 'type_lot': loc.get('bail_type_lot') or '',
                'zone_tendue': bool(loc.get('bail_zone_tendue')),
                'forme_juridique': loc.get('bail_forme_juridique') or '',
                'id_societe': loc.get('bail_id_societe') or ''}
    ctx = {'regime': 'Vide', 'type_lot': '', 'zone_tendue': False, 'forme_juridique': '', 'id_societe': ''}
    if loc.get('id_bien_affecte'):
        row = fetchone("""SELECT b.regime_location, b.type_lot, b.zone_tendue, b.id_societe, s.forme_juridique
                          FROM biens b LEFT JOIN societes s ON s.id_societe = b.id_societe
                          WHERE b.id_bien = ?""", (loc['id_bien_affecte'],))
        if row:
            ctx.update(regime=row['regime_location'] or 'Vide', type_lot=row['type_lot'] or '',
                       zone_tendue=bool(row['zone_tendue']), forme_juridique=row['forme_juridique'] or '',
                       id_societe=row['id_societe'] or '')
    return ctx

def analyser_fin_bail(loc, ctx=None, aujourd_hui=None, avec_points=True):
    """Documentation retirée de la version publique."""
    from db.revision_irl import est_regime_commercial
    loc = dict(loc)
    ctx = ctx or contexte_bail_locataire(loc)
    jour = aujourd_hui or _aujourdhui_reconduction()
    regime = ctx['regime']
    commercial = est_regime_commercial(regime)
    terme = _iso_ou_vide(loc.get('date_expiration_bail'))
    brut_l = str(loc.get('date_conge_locataire') or '').strip()
    brut_b = str(loc.get('date_conge_bailleur') or '').strip()
    statut = str(loc.get('statut_locataire') or '').strip()
    id_loc = loc.get('id_locataire') or ''
    points = []

    def _point(code, texte, cible):
        points.append({'code': code, 'texte': texte, 'court': COURT_POINT.get(code, ''), 'cible': cible,
                       'id_locataire': id_loc,
                       'id_societe': ctx.get('id_societe') or ''})

    conge_l, conge_b = _iso_ou_vide(brut_l), _iso_ou_vide(brut_b)

    def _fin_du_precaire():
        """Documentation retirée de la version publique."""
        if avec_points and terme and terme < jour.isoformat():
            _point('bail_precaire_termine',
                   f"Bail précaire arrivé à son terme le {_fr(date.fromisoformat(terme))}. Preneur parti : enregistrez la "
                   "sortie. Preneur resté : corrigez la fin du bail, ou le régime du bien.", 'fiche_locataire')
        return {'fin': terme, 'cause': 'terme', 'points': points}

    def _fin_preavis_locataire():
        """Documentation retirée de la version publique."""
        ligne = ligne_du_bail(regime, ctx['type_lot'], ctx['zone_tendue'])
        motif, saisie = motif_retenu(loc, ligne) if ligne['du'] else ('', '')
        return borner_au_terme(loc, ctx, fin_selon_motif(conge_l, motif, saisie, regime, ctx['type_lot'], ctx['zone_tendue']))

    if statut == 'Sorti':
        depart = date_depart_fiscale(id_loc) if id_loc else None
        fin, cause = depart or terme, 'sortie'
        if conge_l and not commercial:

            due, _raison = calcul_dernier_jour(fiche_du_depart(loc, fin), ctx, fin or '')
            if due > (fin or ''):
                fin, cause = due, 'conge_locataire'
        return {'fin': fin, 'cause': cause, 'points': points}

    if avec_points and ((brut_l and not conge_l) or (brut_b and not conge_b)):
        _point('conge_illisible', 'Date de congé illisible : à corriger', 'fiche_locataire')
    if (conge_l or conge_b) and not terme and avec_points:
        _point('conge_sans_echeance', "Congé saisi sans échéance du bail : complétez la date d'expiration",
               'fiche_locataire')
    if conge_l or conge_b:
        if commercial:

            if _est_precaire(regime):
                return _fin_du_precaire()
            if avec_points:
                _point('conge_commercial', "Congé d'un bail commercial : enregistrez la sortie à sa date d'effet "
                                           "(art. L145-4 et L145-9)", 'sortie')
            return {'fin': '', 'cause': 'conge_commercial', 'points': points}
        if avec_points and conge_bailleur_trop_tard(conge_b, terme, ctx, loc.get('date_entree_bail')):
            article = ligne_du_bail(regime, ctx['type_lot'], ctx['zone_tendue'])['article']
            _point('conge_bailleur_tardif',
                   f'Congé du bailleur reçu trop tard : il est nul si le locataire reste ({article} I)', 'fiche_locataire')
        if not conge_l:
            return {'fin': terme, 'cause': 'conge_bailleur', 'points': points}
        fin, borne = _fin_preavis_locataire()
        if avec_points and fin < jour.isoformat() and statut == 'Actif':
            _point('fin_preavis_passee', 'Fin de préavis passée : enregistrer la sortie', 'sortie')

        return {'fin': fin, 'cause': 'terme_borne_preavis' if borne else 'conge_locataire', 'points': points}
    if commercial:
        if _est_precaire(regime):
            return _fin_du_precaire()
        if avec_points and terme and terme <= jour.isoformat():
            _point('tacite_prolongation_commerciale',
                   f"Bail commercial en tacite prolongation depuis le {_fr(date.fromisoformat(terme))} (art. L145-9)",
                   'fiche_locataire')
        return {'fin': '', 'cause': 'prolongation_commerciale', 'points': points}
    tacite = loc.get('renouvellement_tacite') in (1, '1', True)
    if tacite and terme:
        duree, _motif = duree_reconduction_tacite(regime, ctx['forme_juridique'],
                                                  loc.get('date_entree_bail'), terme)
        if duree:
            if avec_points:
                nouvelle = (date.fromisoformat(terme) + relativedelta(years=duree)).isoformat()
                if terme <= jour.isoformat():
                    _point('reconduction_a_enregistrer', point_reconduction(nouvelle), 'renouvellement')
                    sci = point_sci_familiale(ctx['forme_juridique'], ctx.get('id_societe'), duree)
                    if sci:
                        points.append({**sci, 'id_locataire': id_loc})
            return {'fin': '', 'cause': 'reconduction', 'points': points}
    return {'fin': terme, 'cause': 'terme', 'points': points}

def point_loyer_du_preavis(id_locataire, depart=None, *, motif=None, date_fin=None):
    """Documentation retirée de la version publique."""
    row = fetchone("SELECT * FROM locataires WHERE id_locataire = ?", (id_locataire,))
    if not row:
        return ''
    loc = dict(row)
    if motif is not None:
        loc.update(motif_fin_loyer=motif, date_fin_loyer=date_fin or '')
    conge = _iso_ou_vide(loc.get('date_conge_locataire'))
    depart = _iso_ou_vide(depart) or date_depart_fiscale(id_locataire) or ''
    if not conge:
        return ''
    from db.fin_loyer import texte_du
    from db.loyer_du_bail import fiche_pour_mois
    try:
        with get_db_context() as conn:
            fiche = fiche_pour_mois(conn, loc, (depart or conge)[:7])
    except RefusMetier:
        return ''
    contexte = contexte_bail_locataire(fiche)
    fin, raison = calcul_dernier_jour(fiche, contexte, depart or conge)
    ligne = ligne_du_bail(contexte['regime'], contexte['type_lot'], contexte['zone_tendue'])
    if ligne['au_choix'] and not motif_retenu(fiche, ligne)[0]:
        preavis = fin_selon_motif(conge, '', '', contexte['regime'], contexte['type_lot'], contexte['zone_tendue'])
        return CONTRAT_A_VERIFIER if borner_au_terme(fiche, contexte, preavis)[0] > (depart or conge) else ''
    if raison != 'incertain' and depart and fin <= depart:
        return ''
    return texte_du(fin, raison, ligne['article'])

def get_points_baux(id_societe=None):
    """Documentation retirée de la version publique."""
    filtre, params = '', []
    if id_societe:
        filtre, params = ' AND b.id_societe = ?', [id_societe]
    rows = fetchall(f"""
        SELECT l.*, b.adresse_complete, b.regime_location AS bail_regime, b.type_lot AS bail_type_lot,
               b.zone_tendue AS bail_zone_tendue, b.id_societe AS bail_id_societe,
               s.forme_juridique AS bail_forme_juridique
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        WHERE l.statut_locataire = 'Actif' AND l.archive = 0{filtre}
        ORDER BY l.identite_complete
    """, tuple(params))
    points = []
    for r in rows:
        loc = dict(r)
        for p in analyser_fin_bail(loc)['points']:
            points.append({**p, 'identite_complete': loc.get('identite_complete') or '',
                           'adresse_complete': loc.get('adresse_complete') or ''})
    return points

def get_baux_a_renouveler(jours_horizon=90, id_societe=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        if id_societe:
            rows = conn.execute("""
                SELECT l.id_locataire, l.identite_complete, l.date_entree_bail,
                       l.date_expiration_bail, l.renouvellement_tacite,
                       l.date_conge_bailleur, l.date_conge_locataire,
                       l.date_dernier_renouvellement,
                       b.id_bien, b.adresse_complete, b.regime_location, b.id_societe,
                       s.forme_juridique
                FROM locataires l
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                LEFT JOIN societes s ON s.id_societe = b.id_societe
                WHERE l.statut_locataire = 'Actif'
                  AND l.date_expiration_bail != ''
                  AND l.date_expiration_bail <= date('now', ?)
                  AND l.renouvellement_tacite = 1
                  AND (l.date_conge_bailleur IS NULL OR l.date_conge_bailleur = '')
                  AND (l.date_conge_locataire IS NULL OR l.date_conge_locataire = '')
                  AND b.id_societe = ?
                ORDER BY l.date_expiration_bail
            """, (f'+{jours_horizon} days', id_societe)).fetchall()
        else:
            rows = conn.execute("""
                SELECT l.id_locataire, l.identite_complete, l.date_entree_bail,
                       l.date_expiration_bail, l.renouvellement_tacite,
                       l.date_conge_bailleur, l.date_conge_locataire,
                       l.date_dernier_renouvellement,
                       b.id_bien, b.adresse_complete, b.regime_location, b.id_societe,
                       s.forme_juridique
                FROM locataires l
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                LEFT JOIN societes s ON s.id_societe = b.id_societe
                WHERE l.statut_locataire = 'Actif'
                  AND l.date_expiration_bail != ''
                  AND l.date_expiration_bail <= date('now', ?)
                  AND l.renouvellement_tacite = 1
                  AND (l.date_conge_bailleur IS NULL OR l.date_conge_bailleur = '')
                  AND (l.date_conge_locataire IS NULL OR l.date_conge_locataire = '')
                ORDER BY l.date_expiration_bail
            """, (f'+{jours_horizon} days',)).fetchall()

    resultats = []
    today = _aujourdhui_reconduction()
    for r in rows:
        try:
            d_exp = date.fromisoformat(r['date_expiration_bail'])
        except (ValueError, TypeError):
            continue

        jours_restants = (d_exp - today).days
        regime = (r['regime_location'] or 'Vide')

        duree_renouvellement, motif_refus = duree_reconduction_tacite(
            regime, r['forme_juridique'], r['date_entree_bail'], r['date_expiration_bail'])
        if duree_renouvellement:
            nouvelle_expiration = (d_exp + relativedelta(years=duree_renouvellement)).isoformat()
        else:
            nouvelle_expiration = ''

        if jours_restants < 0:
            statut = 'expiré'
        elif jours_restants <= 30:
            statut = 'imminent'
        else:
            statut = 'a_venir'

        resultats.append({
            **dict(r),
            'jours_restants': jours_restants,
            'regime': regime,
            'duree_renouvellement': duree_renouvellement,
            'nouvelle_expiration': nouvelle_expiration,
            'statut_renouvellement': statut,
            'motif_refus': motif_refus,

            'reconductible_maintenant': bool(duree_renouvellement) and jours_restants <= 0,

            'point': point_reconduction(nouvelle_expiration) if (duree_renouvellement and jours_restants <= 0) else '',
            'point_sci': point_sci_familiale(r['forme_juridique'], r['id_societe'], duree_renouvellement),
        })

    return resultats

def renouveler_bail_tacite(id_locataire, ip_source=''):
    """Documentation retirée de la version publique."""
    today = _aujourdhui_reconduction()
    with get_db_context(commit=True) as conn:
        loc = conn.execute(
            "SELECT * FROM locataires WHERE id_locataire = ?", (id_locataire,)
        ).fetchone()
        if not loc:
            return None
        _refuser_si_fiche_non_reconductible(loc)

        bien = conn.execute(
            """SELECT b.regime_location, s.forme_juridique, b.id_societe, b.dpe_classe
               FROM biens b LEFT JOIN societes s ON s.id_societe = b.id_societe
               WHERE b.id_bien = ?""",
            (loc['id_bien_affecte'],)
        ).fetchone()
        regime = (bien['regime_location'] if bien else 'Vide') or 'Vide'
        forme = bien['forme_juridique'] if bien else ''

        try:
            d_exp = date.fromisoformat(loc['date_expiration_bail'])
        except (ValueError, TypeError):
            return None

        duree, motif_refus = duree_reconduction_tacite(
            regime, forme, loc['date_entree_bail'], loc['date_expiration_bail'])
        if motif_refus:
            raise RefusMetier(motif_refus)
        if d_exp > today:
            raise RefusMetier(
                f"Reconduction tacite impossible avant le terme : le bail expire le {_fr(d_exp)}. "
                "Revenez à cette date ou après.")

        nouvelle_exp = d_exp + relativedelta(years=duree)
        reconduction = d_exp.isoformat()
        conn.execute("""
            UPDATE locataires
            SET date_expiration_bail = ?,
                date_dernier_renouvellement = ?
            WHERE id_locataire = ?
        """, (nouvelle_exp.isoformat(), reconduction, id_locataire))

        etat_reference, qualification_avant, demande_en_attente = _aligner_reference_irl_sur_reconduction(
            conn, id_locataire, d_exp)
        avertissement_decence = _avertissement_decence_reconduction(
            conn, id_locataire, bien['dpe_classe'] if bien else '', d_exp)

    avant = (f"expiration={loc['date_expiration_bail']}, "
             f"dernier_renouvellement={loc['date_dernier_renouvellement'] or '(vide)'}")
    apres = f"expiration={nouvelle_exp.isoformat()}, dernier_renouvellement={reconduction}"
    description = (f"Renouvellement tacite appliqué : reconduction du {reconduction} "
                   f"pour {duree} an(s), nouvelle expiration {nouvelle_exp.isoformat()}")
    if etat_reference == 'alignee':
        description += (f" ; date de conclusion/reconduction des références IRL alignée "
                        f"({qualification_avant} -> {reconduction})")
    elif etat_reference == 'retenue':
        description += (f" ; date de conclusion/reconduction des références IRL CONSERVÉE au {qualification_avant} : "
                        f"la révision demandée le {demande_en_attente} n'est pas encore appliquée et s'apprécie "
                        "au contrat en vigueur à cette date")
    if avertissement_decence:
        description += ' ; ' + avertissement_decence
    enregistrer_action('renouvellement_bail', 'locataire', id_locataire, description,
                       detail_avant=avant, detail_apres=apres, ip_source=ip_source,
                       id_societe=(bien['id_societe'] if bien else None))
    return nouvelle_exp.isoformat()

def _avertissement_decence_reconduction(conn, id_locataire, classe_dpe, date_reconduction):
    """Documentation retirée de la version publique."""
    from services.decence_energetique import classe_interdite, message_interdiction
    classe = (classe_dpe or '').strip().upper()
    if classe not in ('E', 'F', 'G'):
        return ''
    ligne = conn.execute('SELECT territoire FROM contrats_revision_irl WHERE id_locataire=?',
                         (id_locataire,)).fetchone()
    territoire = ligne['territoire'] if ligne else None
    interdit, effet = classe_interdite(classe, date_reconduction, territoire)
    if not interdit:
        return ''
    return ("AVERTISSEMENT (non bloquant) : reconduction du " + date_reconduction.isoformat()
            + " d'un logement classé DPE " + classe + ". "
            + message_interdiction(classe, effet, territoire)
            + " La reconduction est appliquée ; faites réaliser les travaux ou régularisez la situation.")

def avertissement_decence_reconduction(id_locataire):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        loc = conn.execute(
            """SELECT l.date_dernier_renouvellement, b.dpe_classe
               FROM locataires l LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
               WHERE l.id_locataire = ?""", (id_locataire,)).fetchone()
        if not loc:
            return ''
        try:
            reconduction = date.fromisoformat(loc['date_dernier_renouvellement'])
        except (ValueError, TypeError):
            return ''
        return _avertissement_decence_reconduction(conn, id_locataire, loc['dpe_classe'], reconduction)

def _refuser_si_fiche_non_reconductible(loc):
    """Documentation retirée de la version publique."""
    if (loc['statut_locataire'] or '') != 'Actif':
        raise RefusMetier(f"Reconduction tacite impossible : le locataire n'est pas actif (statut « {loc['statut_locataire'] or 'vide'} »). "
                         "Si le dossier doit être rouvert, corrigez le champ « Statut » dans la fiche du locataire.")
    conges = [(libelle, loc[colonne]) for libelle, colonne in (
        ('bailleur', 'date_conge_bailleur'), ('locataire', 'date_conge_locataire')) if (loc[colonne] or '').strip()]
    if conges:
        detail = ' et '.join(f"par le {libelle} le {valeur}" for libelle, valeur in conges)
        raise RefusMetier(f"Reconduction tacite impossible : un congé est enregistré ({detail}). Si le congé est annulé, "
                         "effacez « Date de congé donné par le bailleur » / « Date de congé donné par le locataire » "
                         "dans la fiche du locataire.")
    if loc['renouvellement_tacite'] != 1:
        raise RefusMetier("Reconduction tacite impossible : la reconduction tacite est désactivée sur ce bail. "
                         "Pour la rétablir, cochez « Reconduction tacite » dans la fiche du locataire.")

def _aligner_reference_irl_sur_reconduction(conn, id_locataire, reconduction):
    """Documentation retirée de la version publique."""
    existe = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='contrats_revision_irl'").fetchone()
    if not existe:
        return '', '', ''
    ligne = conn.execute(
        "SELECT date_contrat_regime, date_demande FROM contrats_revision_irl WHERE id_locataire = ?",
        (id_locataire,)).fetchone()
    if not ligne or not ligne[0]:
        return '', '', ''
    try:
        ancienne = date.fromisoformat(str(ligne[0])[:10])
    except ValueError:
        return '', '', ''
    if ancienne >= reconduction:
        return '', '', ''
    try:
        demande = date.fromisoformat(str(ligne[1])[:10]) if ligne[1] else None
    except ValueError:
        demande = None
    if demande and reconduction > demande:
        historique = conn.execute("SELECT MAX(date_revision) FROM historique_revisions WHERE id_locataire = ?",
                                  (id_locataire,)).fetchone()[0]
        derniere = conn.execute("SELECT date_derniere_revision FROM locataires WHERE id_locataire = ?",
                                (id_locataire,)).fetchone()[0]
        if max(str(historique or ''), str(derniere or '')) < demande.isoformat():
            return 'retenue', ancienne.isoformat(), demande.isoformat()
    conn.execute("UPDATE contrats_revision_irl SET date_contrat_regime = ? WHERE id_locataire = ?",
                 (reconduction.isoformat(), id_locataire))
    return 'alignee', ancienne.isoformat(), demande.isoformat() if demande else ''

def renouveler_bail(id_locataire, nouveau_bail_data, id_bail_precedent=None):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:

        from db.loyer_du_bail import appliquer_renouvellements_echus
        appliquer_renouvellements_echus(conn)

        if not id_bail_precedent:
            row = conn.execute(
                """SELECT id_bail FROM baux
                   WHERE id_locataire=? AND statut IN ('Signé', 'Actif', 'Importé', 'En cours')
                   ORDER BY version DESC, date_debut DESC LIMIT 1""",
                (id_locataire,),
            ).fetchone()
            if row:
                id_bail_precedent = row['id_bail']

        version = 1
        if id_bail_precedent:
            prev = conn.execute(
                "SELECT version FROM baux WHERE id_bail=?",
                (id_bail_precedent,),
            ).fetchone()
            if prev and prev['version']:
                version = prev['version'] + 1

            conn.execute(
                "UPDATE baux SET statut='Renouvelé' WHERE id_bail=? AND NOT ("
                "type_bail='Renouvellement' AND statut='Signé' AND COALESCE(date_generation,'') != '' "
                "AND NOT EXISTS (SELECT 1 FROM historique_revisions h WHERE h.id_locataire=baux.id_locataire "
                "AND h.indice='Renouvellement' AND h.date_revision=substr(baux.date_debut,1,10)))",
                (id_bail_precedent,),
            )

        cur = conn.execute(
            """INSERT INTO baux
                (id_locataire, version, type_bail, statut, date_debut, date_fin,
                 notes, id_bail_precedent, motif_renouvellement,
                 loyer_hc_bail, charges_bail, depot_garantie_bail, regime_location, indice_revision_applicable,
                 date_generation)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (id_locataire, version,
             nouveau_bail_data.get('type_bail', 'Renouvellement'),
             'Brouillon',
             nouveau_bail_data.get('date_debut', ''),
             nouveau_bail_data.get('date_fin', ''),
             nouveau_bail_data.get('notes', ''),
             id_bail_precedent,
             nouveau_bail_data.get('motif', 'Tacite'),
             nouveau_bail_data.get('loyer_hc', 0),
             nouveau_bail_data.get('charges', 0),
             nouveau_bail_data.get('depot_garantie', 0),
             nouveau_bail_data.get('regime', ''),
             _indice_bail_deduit(conn, id_locataire, nouveau_bail_data.get('regime', '')),
             date.today().isoformat()),
        )
        return cur.lastrowid

def get_historique_baux(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchall(
        """SELECT b.*, bp.date_debut as date_debut_precedent
           FROM baux b
           LEFT JOIN baux bp ON b.id_bail_precedent = bp.id_bail
           WHERE b.id_locataire=?
           ORDER BY b.version DESC, b.date_debut DESC""",
        (id_locataire,))

def get_bail_initial(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchone(
        """SELECT * FROM baux
           WHERE id_locataire=?
           AND (id_bail_precedent IS NULL OR id_bail_precedent = 0)
           ORDER BY date_debut ASC LIMIT 1""",
        (id_locataire,))

class BailLegacyRefuse(Exception):
    """Documentation retirée de la version publique."""

    def __init__(self, motif, message, id_bien=''):
        super().__init__(message)
        self.motif = motif
        self.message = message
        self.id_bien = id_bien

def bail_legacy_depuis_fiche(conn, id_locataire):
    """Documentation retirée de la version publique."""
    if not id_locataire:
        return None
    loc = conn.execute("SELECT * FROM locataires WHERE id_locataire=?", (id_locataire,)).fetchone()
    if loc is None:
        return None
    if conn.execute("SELECT 1 FROM baux WHERE id_locataire=? LIMIT 1", (id_locataire,)).fetchone():
        return None
    date_entree = (loc['date_entree_bail'] or '').strip()
    date_expiration = (loc['date_expiration_bail'] or '').strip()
    if not date_entree or not date_expiration:
        return None
    id_bien = (loc['id_bien_affecte'] or '') if 'id_bien_affecte' in loc.keys() else ''
    regime = ''
    if id_bien:
        bien = conn.execute("SELECT regime_location FROM biens WHERE id_bien=?", (id_bien,)).fetchone()
        if bien and (bien['regime_location'] or '').strip():
            regime = bien['regime_location']
    aujourdhui = date.today().isoformat()
    return {
        'id_bail': None, 'id_locataire': id_locataire, 'version': 1, 'type_bail': 'Importé', 'statut': 'Importé',
        'date_generation': aujourdhui, 'date_signature': date_entree, 'date_debut': date_entree, 'date_fin': date_expiration,
        'notes': ("Cree depuis la fiche du locataire (dates d'entree et d'expiration) le "
                  f"{aujourdhui}, a la demande du bailleur, car aucun bail n'etait enregistre en table baux."),
        'chemin_fichier': '', 'genere_app': 0, 'id_bail_precedent': None, 'motif_renouvellement': '',
        'loyer_hc_bail': loc['loyer_hc_bail'] if 'loyer_hc_bail' in loc.keys() else 0,
        'charges_bail': loc['charges_bail'] if 'charges_bail' in loc.keys() else 0,
        'depot_garantie_bail': loc['depot_garantie'] if 'depot_garantie' in loc.keys() else 0,
        'regime_location': regime,
        'loyer_ht_cents': None, 'tva_taux': None, 'loyer_ttc_cents': None, 'periodicite_loyer': 'mensuelle',
        'indice_revision_applicable': _indice_bail_deduit(conn, id_locataire, regime),
        'reconstitue': True, 'regime_a_renseigner': not regime, 'id_bien': id_bien,
    }

COLONNES_BAIL_LEGACY = (
    'id_locataire', 'version', 'type_bail', 'statut', 'date_generation', 'date_signature', 'date_debut', 'date_fin',
    'notes', 'genere_app', 'id_bail_precedent', 'motif_renouvellement', 'loyer_hc_bail', 'charges_bail',
    'depot_garantie_bail', 'regime_location', 'indice_revision_applicable')

def materialiser_bail_legacy(id_locataire, ip_source=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:

        conn.execute('BEGIN IMMEDIATE')
        bail = bail_legacy_depuis_fiche(conn, id_locataire)
        if bail is None:
            return None
        if bail['regime_a_renseigner']:
            raise BailLegacyRefuse(
                'regime_bien_vide',
                "Le régime du bien (location vide, meublée, commerciale…) n'est pas renseigné : le bail ne peut pas être "
                "créé sans lui.", bail['id_bien'])
        cur = conn.execute(
            "INSERT INTO baux (" + ', '.join(COLONNES_BAIL_LEGACY) + ") VALUES ("
            + ', '.join('?' for _ in COLONNES_BAIL_LEGACY) + ")",
            tuple(bail[c] for c in COLONNES_BAIL_LEGACY))
        new_id = cur.lastrowid
        conn.execute(
            """INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres,
                                          ip_source, est_automatique)
               VALUES ('creation', 'bail', ?, ?, '', ?, ?, 0)""",
            (str(new_id),
             f"Bail créé depuis la fiche du locataire {id_locataire} (geste « Créer le bail depuis la fiche »)",
             f"version 1, du {bail['date_debut']} au {bail['date_fin']}, régime {bail['regime_location']}", ip_source or ''))
    logging.info("Bail v1 cree depuis la fiche (geste explicite) pour %s, id_bail=%s", id_locataire, new_id)
    return new_id

def get_bail_en_cours(id_locataire):
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        bail = conn.execute(
            """SELECT * FROM baux
               WHERE id_locataire=?
               AND statut IN ('Signé', 'Actif', 'Brouillon', 'Importé', 'En cours')
               ORDER BY version DESC, date_debut DESC LIMIT 1""",
            (id_locataire,)).fetchone()
        if bail:
            return dict(bail)
        return bail_legacy_depuis_fiche(conn, id_locataire)

def creer_etat_lieux(id_locataire, id_bien, type_edl, date_edl, realise_par=''):
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    with get_db_context(commit=True) as conn:
        cur = conn.execute("""INSERT INTO etats_lieux
            (id_locataire, id_bien, type_edl, date_edl, realise_par, date_creation)
            VALUES (?,?,?,?,?,?)""",
            (id_locataire, id_bien, type_edl, date_edl, realise_par, _date.today().isoformat()))
        id_edl = cur.lastrowid
        ordre = 0
        for nom_piece, elements in PIECES_TYPE_EDL.items():
            cur_piece = conn.execute(
                "INSERT INTO edl_pieces (id_edl, nom_piece, ordre) VALUES (?,?,?)",
                (id_edl, nom_piece, ordre))
            id_piece = cur_piece.lastrowid
            for nom_elem in elements:
                conn.execute(
                    "INSERT INTO edl_elements (id_piece, nom_element) VALUES (?,?)",
                    (id_piece, nom_elem))
            ordre += 1
    return id_edl

def get_etat_lieux(id_edl):
    """Documentation retirée de la version publique."""
    edl = fetchone("SELECT * FROM etats_lieux WHERE id_edl=?", (id_edl,))
    if not edl:
        return None
    pieces = fetchall(
        "SELECT * FROM edl_pieces WHERE id_edl=? ORDER BY ordre", (id_edl,))
    for p in pieces:
        p['elements'] = fetchall(
            "SELECT * FROM edl_elements WHERE id_piece=? ORDER BY id_element",
            (p['id_piece'],))
    edl['pieces'] = pieces
    return edl

def get_etats_lieux_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchall(
        """SELECT * FROM etats_lieux
           WHERE id_locataire=? AND (archive=0 OR archive IS NULL)
           ORDER BY date_edl DESC""",
        (id_locataire,))

def get_etats_lieux_bien(id_bien):
    """Documentation retirée de la version publique."""
    return fetchall(
        """SELECT el.*, l.identite_complete
           FROM etats_lieux el
           LEFT JOIN locataires l ON el.id_locataire = l.id_locataire
           WHERE el.id_bien=? AND (el.archive=0 OR el.archive IS NULL)
           ORDER BY el.date_edl DESC""",
        (id_bien,))

def sauvegarder_edl_elements(id_edl, elements_data):
    """Documentation retirée de la version publique."""
    for elem in elements_data:
        execute("""UPDATE edl_elements SET etat=?, commentaire=?, renseigne=1
                   WHERE id_element=?""",
                (elem['etat'], elem.get('commentaire', ''), elem['id_element']))

def get_elements_edl_non_renseignes(id_edl):
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT p.nom_piece, e.nom_element
        FROM edl_elements e
        JOIN edl_pieces p ON e.id_piece = p.id_piece
        WHERE p.id_edl=? AND (e.renseigne=0 OR e.renseigne IS NULL)
        ORDER BY p.ordre, e.id_element
    """, (id_edl,))

def comparer_edl_entree_sortie(id_locataire, id_bien):
    """Documentation retirée de la version publique."""
    entree = fetchone(
        """SELECT id_edl FROM etats_lieux
           WHERE id_locataire=? AND id_bien=? AND type_edl='Entree'
           AND statut IN ('Validé','Signé')
           ORDER BY date_edl DESC LIMIT 1""",
        (id_locataire, id_bien))
    sortie = fetchone(
        """SELECT id_edl FROM etats_lieux
           WHERE id_locataire=? AND id_bien=? AND type_edl='Sortie'
           AND statut IN ('Validé','Signé')
           ORDER BY date_edl DESC LIMIT 1""",
        (id_locataire, id_bien))
    if not entree or not sortie:
        return []
    elems_entree = fetchall("""
        SELECT p.nom_piece, e.nom_element, e.etat as etat_entree, e.commentaire as commentaire_entree
        FROM edl_elements e
        JOIN edl_pieces p ON e.id_piece = p.id_piece
        WHERE p.id_edl=?
    """, (entree['id_edl'],))
    elems_sortie = fetchall("""
        SELECT p.nom_piece, e.nom_element, e.etat as etat_sortie, e.commentaire as commentaire_sortie
        FROM edl_elements e
        JOIN edl_pieces p ON e.id_piece = p.id_piece
        WHERE p.id_edl=?
    """, (sortie['id_edl'],))
    idx_entree = {(e['nom_piece'], e['nom_element']): e for e in elems_entree}
    degradations = []
    etats_ordre = {'Neuf': 0, 'Bon': 1, 'Usure normale': 2, 'Dégradé': 3, 'Hors service': 4}
    for s in elems_sortie:
        cle = (s['nom_piece'], s['nom_element'])
        if cle in idx_entree:
            e = idx_entree[cle]
            if etats_ordre.get(s['etat_sortie'], 0) > etats_ordre.get(e['etat_entree'], 0):
                degradations.append({
                    'piece': s['nom_piece'],
                    'element': s['nom_element'],
                    'etat_entree': e['etat_entree'],
                    'etat_sortie': s['etat_sortie'],
                    'commentaire_entree': e.get('commentaire_entree', ''),
                    'commentaire_sortie': s.get('commentaire_sortie', ''),
                })
    return degradations

def edl_entree_validee_existe(id_locataire, id_bien):
    """Documentation retirée de la version publique."""
    row = fetchone("""
        SELECT 1 FROM etats_lieux
        WHERE id_locataire = ? AND id_bien = ? AND type_edl = 'Entree'
          AND statut IN ('Validé','Signé')
          AND (archive = 0 OR archive IS NULL)
        LIMIT 1
    """, (id_locataire, id_bien))
    return bool(row)

def sortie_enregistree(id_locataire, loc):
    """Documentation retirée de la version publique."""
    return (loc.get('statut_locataire') == 'Sorti'
            or bool(fetchone("SELECT 1 FROM restitutions_dg WHERE id_locataire = ? LIMIT 1", (id_locataire,))))

def depot_deja_restitue(id_locataire, lire=fetchone):
    """Documentation retirée de la version publique."""
    ligne = lire("""SELECT r.statut, r.date_restitution FROM restitutions_dg r JOIN locataires l ON l.id_locataire = r.id_locataire
        WHERE r.id_locataire = ? AND l.statut_locataire = 'Sorti' ORDER BY r.rowid DESC LIMIT 1""", (id_locataire,))
    return ligne if ligne and ligne['statut'] == 'Restitué' else None

def depot_rendu_avant_la_sortie(id_locataire, lire=fetchone):
    """Documentation retirée de la version publique."""
    ligne = lire("""SELECT r.*, l.statut_locataire, l.date_entree_bail FROM restitutions_dg r
        JOIN locataires l ON l.id_locataire = r.id_locataire WHERE r.id_locataire = ? ORDER BY r.rowid DESC LIMIT 1""", (id_locataire,))
    if not ligne or ligne['statut'] != 'Restitué' or ligne['statut_locataire'] == 'Sorti':
        return None
    return None if '' < (ligne['date_remise_cles'] or '') < (ligne['date_entree_bail'] or '') else dict(ligne)

def dire_depot_rendu(ligne):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import _net_restant_du
    from db.depot_virements import virements_actifs
    from helpers import montant_fr
    try:
        rendu, depot = _net_restant_du(ligne, 0), int(ligne.get('montant_dg') or ligne.get('depot_initial') or 0)
    except (TypeError, ValueError):
        return None
    try:
        jour = date.fromisoformat(str(ligne.get('date_restitution') or '')[:10])
    except ValueError:
        jour = None
    vire = sum(v['montant'] for v in virements_actifs(ligne))
    return {'rendu': rendu, 'depot': depot, 'jour': jour.isoformat() if jour else '',
            'phrase': montant_fr(rendu) + ' rendus' + (f" le {jour.strftime('%d/%m/%Y')}" if jour else '')
            + (f", puis {montant_fr(vire)} virés ensuite" if vire else '')}

def refus_depot_deja_rendu(ligne, valeurs):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    dit = dire_depot_rendu(ligne)
    if dit is None:
        return ("Sortie non enregistrée : le dépôt est déjà noté « Restitué », mais une de ses sommes n'est pas lisible. "
                "Corrigez-la d'abord sur la page du dépôt de garantie.")
    if (valeurs['statut'] == 'Restitué' and valeurs['montant_restitue'] == dit['rendu']
            and (not dit['jour'] or valeurs['date_restitution'] == dit['jour'])):
        return ''
    return (f"Sortie non enregistrée : le dépôt est déjà noté « Restitué », {dit['phrase']}. Pour finir ici, mettez "
            f"{montant_fr(dit['depot'])} de dépôt, {montant_fr(max(0, dit['depot'] - dit['rendu']))} de retenues au total, le statut "
            f"« Restitué »" + (f" et la date de restitution {date.fromisoformat(dit['jour']).strftime('%d/%m/%Y')}" if dit['jour'] else '')
            + ". Pour corriger la somme rendue, passez d'abord par la page du dépôt de garantie."
            + ('' if ligne.get('date_remise_cles') else
               " Si ce dépôt est celui d'un ancien séjour, notez-y seulement la date de remise des clés de ce séjour."))

def get_timeline_sortie(id_locataire, loc):
    """Documentation retirée de la version publique."""
    id_bien = loc.get('id_bien_affecte') or ''
    timeline = []

    date_conge = (loc.get('date_conge_locataire') or
                  loc.get('date_conge_bailleur') or '')
    timeline.append({
        'label': 'Congé reçu', 'date': date_conge, 'fait': bool(date_conge),
        'en_cours': False,
        'endpoint': 'locatif.conge_detail', 'params': {'id_locataire': id_locataire},
    })

    edl_sortie = fetchone("""
        SELECT id_edl, date_edl, statut FROM etats_lieux
        WHERE id_locataire = ? AND type_edl = 'Sortie'
          AND (archive = 0 OR archive IS NULL)
        ORDER BY date_edl DESC LIMIT 1
    """, (id_locataire,))
    edl_sortie_fait = bool(edl_sortie)
    edl_sortie_valide = bool(edl_sortie and (edl_sortie['statut'] or '') in ('Validé', 'Signé'))
    if edl_sortie:
        endpoint_edl = 'edl.edl_detail'
        params_edl = {'id_edl': edl_sortie['id_edl']}
    elif id_bien:
        endpoint_edl = 'edl.edl_nouveau'
        params_edl = {'id_bien': id_bien}
    else:
        endpoint_edl, params_edl = '', {}
    timeline.append({
        'label': 'EDL sortie', 'date': edl_sortie['date_edl'] if edl_sortie else '',
        'fait': edl_sortie_fait, 'en_cours': not edl_sortie_fait,
        'endpoint': endpoint_edl, 'params': params_edl,
    })

    timeline.append({
        'label': 'EDL validé', 'date': '', 'fait': edl_sortie_valide,
        'en_cours': edl_sortie_fait and not edl_sortie_valide,
        'endpoint': ('edl.edl_detail' if edl_sortie else ''),
        'params': ({'id_edl': edl_sortie['id_edl']} if edl_sortie else {}),
    })

    comparaison_possible = bool(
        id_bien and edl_sortie_valide and edl_entree_validee_existe(id_locataire, id_bien)
    )
    timeline.append({
        'label': 'Comparaison', 'date': '', 'fait': False,
        'en_cours': comparaison_possible,
        'endpoint': ('edl.edl_comparer' if comparaison_possible else ''),
        'params': ({'id_locataire': id_locataire, 'id_bien': id_bien}
                   if comparaison_possible else {}),
    })

    depot_ouvert = sortie_enregistree(id_locataire, loc)
    rest = fetchone("""
        SELECT statut FROM restitutions_dg
        WHERE id_locataire = ?
        ORDER BY rowid DESC LIMIT 1
    """, (id_locataire,))
    dg_en_cours = bool(rest)
    dg_restitue = bool(rest and (rest['statut'] or '') == 'Restitué')
    timeline.append({
        'label': 'DG en cours', 'date': '', 'fait': dg_en_cours,
        'en_cours': edl_sortie_fait and not dg_en_cours,
        'endpoint': ('locatif.dg_restitution' if depot_ouvert else ''), 'params': {'id_locataire': id_locataire},
    })
    timeline.append({
        'label': 'DG restitué', 'date': '', 'fait': dg_restitue,
        'en_cours': dg_en_cours and not dg_restitue,
        'endpoint': ('locatif.dg_restitution' if depot_ouvert else ''), 'params': {'id_locataire': id_locataire},
    })

    return timeline
