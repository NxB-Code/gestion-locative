"""Documentation retirée de la version publique."""
import hashlib
import logging
import os
import re
import unicodedata
import uuid
from datetime import date, datetime
from db.core import get_db_context, fetchall, fetchone, execute, BASE_DIR, UPLOAD_DIR
from services.refus_metier import RefusMetier

TYPES_DOCS_BIEN = [

    'DPE (Diagnostic de Performance Énergétique)',
    'Diagnostic amiante (DTA — avant 1997)',
    'Diagnostic plomb (CREP — avant 1949)',
    'Diagnostic électricité (installation > 15 ans)',
    'Diagnostic gaz (installation > 15 ans)',
    'État des risques et pollutions (ERP)',
    'Mesurage loi Boutin (surface habitable)',
    'Diagnostic termites',
    'Assainissement non collectif (SPANC)',

    'Assurance PNO (Propriétaire Non Occupant)',
    'Taxe foncière',
    'Titre de propriété',
    'Règlement de copropriété',
    'Procès-verbal AG copropriété',

    'Contrat de syndic',

    'Acte juridique',
    'Document technique',
    'Autre',
]

TYPES_DOCS_LOCATAIRE = [
    'Contrat de bail',
    'Avenant au bail',
    'Bail garage / parking',
    'Courrier reconduction tacite (info)',
    'État des lieux entrée',
    'État des lieux sortie',
    'Solde de tout compte signé',
    'Attestation assurance MRH',
    'Justificatif de domicile',
    "Pièce d'identité",
    'Justificatifs revenus',
    'Quittances de loyer',
    'Acte de cautionnement (garant)',
    'Notice information locataire (décret 2015-587)',
    'Autre',
]

TYPES_DOCS_REMIS_LOCATAIRE = [
    'Reçu',
    "Avis d'échéance",
    'Lettre de révision',
    'Relance',
    'Restitution du dépôt',
    'Facture de loyer',
]

TYPES_DOCS_ARTISAN = [
    'Facture travaux',
    'Devis',
    'Bon d\'intervention',
    'Garantie décennale',
    'Attestation assurance artisan',
    'Contrat d\'entretien',
    'Autre',
]

TYPES_DOCS_ASSURANCE = [
    'Déclaration de sinistre',
    'Rapport d\'expertise',
    'Courrier compagnie d\'assurance',
    'Courrier adverse',
    'Jugement / décision',
    'Remboursement / indemnisation',
    'Contrat d\'assurance PNO',
    'Autre',
]

TYPES_DOCS_REGULARISATION = [
    'Appel de charges syndic',
    'Décompte de charges définitif',
    'PV d\'assemblée générale',
    'Budget prévisionnel copropriété',
    'Contrat de syndic',
    'Relevé de compteur',
    'Autre',
]

TYPES_DOCS_SOCIETE = [

    'Statuts signés (version en vigueur)',
    'K-bis (extrait RCS)',
    'Avis de situation SIRENE',
    "Attestation d'immatriculation",

    'PV Assemblée Générale Ordinaire (AGO)',
    'PV Assemblée Générale Extraordinaire (AGE)',
    'Rapport de gestion annuel',
    'Comptes annuels approuvés',

    'Mandat de gérance',
    'Procuration (pouvoir de représentation)',
    'Acte de nomination du gérant',

    'Déclaration fiscale annuelle (2044/2031/2065)',
    'Liasse fiscale',
    'Attestation de régularité fiscale',
    'Option TVA (le cas échéant)',

    'Convention de compte bancaire',
    'RIB professionnel',

    'Acte de cession de parts',
    'Avenant aux statuts',
    "Publication JAL (Journal d'Annonces Légales)",

    'Assurance responsabilité civile professionnelle',
    'Attestation décennale (si applicable)',
    'Autre',
]

TYPES_DOCS_GESTIONNAIRE = [
    'Mandat de gestion',
    'Avenant au mandat',
    'CR de gestion annuel',
    'Attestation honoraires',
    'Convention IBAN / mandat de prélèvement',

    'Compte rendu de gestion',
    'Autre',
]

TYPES_DOCS_SYNDIC = [
    'Contrat de syndic',
    "PV d'AG",
    'PV conseil syndical',
    'Appel de fonds',
    'Budget previsionnel',
    'Decompte annuel de charges',
    'Reglement de copropriete',
    "Carnet d'entretien",
    'Etat date',
    'Pre-etat date',
    'Convocation AG',
    'Honoraires syndic',
    'Contrat fournisseur',

    'Appel de fonds copropriété',
    'Attestation fiscale copropriété',
    'État comptable copropriété',
    'Fiche synthétique copropriété',
    'Relevé de compte copropriétaire',
    'Autre',
]

TOUS_TYPES_DOCS = {
    'locataire':     ('Locataire',           TYPES_DOCS_LOCATAIRE[:-1] + TYPES_DOCS_REMIS_LOCATAIRE + ['Autre']),

    'bien':          ('Bien immobilier',      TYPES_DOCS_BIEN[:-1] + ['Inventaire du mobilier (LMNP/LMP)', 'Autre']),
    'societe':       ('Société / Structure',  TYPES_DOCS_SOCIETE),
    'artisan':       ('Artisan / Travaux',    TYPES_DOCS_ARTISAN),
    'assurance':     ('Assurance / Litige',   TYPES_DOCS_ASSURANCE),
    'regularisation':('Régularisation',       TYPES_DOCS_REGULARISATION),
    'gestionnaire':  ('Gestionnaire',         TYPES_DOCS_GESTIONNAIRE),
    'syndic':        ('Syndic',               TYPES_DOCS_SYNDIC),
}

_DOCS_COLS_LIGHT = """
    SELECT d.id_document, d.type_entite, d.id_entite, d.type_document,
           d.nom_fichier, d.date_emission, d.date_expiration, d.statut,
           d.notes, d.chemin_fichier, d.nom_affiche, d.archive, d.date_archive,
           d.chemin_fichier_absolu, d.annee_document, d.niveau_exploitation,
           CASE d.type_entite
             WHEN 'locataire'      THEN l.identite_complete
             WHEN 'bien'           THEN b.adresse_complete
             WHEN 'societe'        THEN s.nom_societe
             WHEN 'artisan'        THEN a.nom
             WHEN 'assurance'      THEN b2.adresse_complete
             WHEN 'regularisation' THEN b3.adresse_complete
             WHEN 'gestionnaire'   THEN ges.nom
             WHEN 'syndic'         THEN sy.nom
           END AS libelle_entite,
           (SELECT s2.nom_societe
              FROM document_biens db_nn
              JOIN biens b_nn ON b_nn.id_bien = db_nn.id_bien
              JOIN societes s2 ON s2.id_societe = b_nn.id_societe
             WHERE db_nn.id_document = d.id_document
             LIMIT 1) AS nom_societe_via_nn,
           COALESCE(NULLIF(d.date_indexation, ''),
                    NULLIF(d.date_emission, ''),
                    '0000-00-00') AS date_ajout_affichee,
           0 AS source_dl,
           CASE
             WHEN d.type_entite='locataire'      AND l.id_locataire IS NOT NULL THEN 1
             WHEN d.type_entite='bien'           AND b.id_bien IS NOT NULL THEN 1
             WHEN d.type_entite='societe'        AND s.id_societe IS NOT NULL THEN 1
             WHEN d.type_entite='artisan'        AND a.id_artisan IS NOT NULL THEN 1
             WHEN d.type_entite='assurance'      AND b2.id_bien IS NOT NULL THEN 1
             WHEN d.type_entite='regularisation' AND b3.id_bien IS NOT NULL THEN 1
             WHEN d.type_entite='gestionnaire'   AND ges.id_gestionnaire IS NOT NULL THEN 1
             WHEN d.type_entite='syndic'         AND sy.id_syndic IS NOT NULL THEN 1
             ELSE 0
           END AS liaison_directe_resolue,
           (SELECT COUNT(*) FROM document_biens db_count WHERE db_count.id_document = d.id_document) AS nb_biens_lies,
           (SELECT COUNT(*) FROM document_locataires dl_count WHERE dl_count.id_document = d.id_document) AS nb_locataires_lies,
           (SELECT GROUP_CONCAT(DISTINCT COALESCE(NULLIF(db_type.type_lien, ''), 'direct'))
              FROM document_biens db_type
             WHERE db_type.id_document = d.id_document) AS types_liens_biens,
           CASE
             WHEN d.annee_document IS NOT NULL AND TRIM(CAST(d.annee_document AS TEXT)) != '' THEN 1
             ELSE 0
           END AS document_datee,
           CASE
             WHEN NULLIF(TRIM(COALESCE(d.date_ocr, '')), '') IS NOT NULL
              AND NULLIF(TRIM(COALESCE(d.ocr_texte_integral, '')), '') IS NOT NULL THEN 1
             ELSE 0
           END AS ocr_disponible"""

_DOCS_COLS_FULL = _DOCS_COLS_LIGHT.rstrip() + ",\n           d.ocr_texte_integral"

_DOCS_COLS = _DOCS_COLS_LIGHT

_DOCS_JOINS = """
    FROM documents d
    LEFT JOIN locataires    l   ON d.type_entite='locataire'      AND d.id_entite=l.id_locataire
    LEFT JOIN biens         b   ON d.type_entite='bien'           AND d.id_entite=b.id_bien
    LEFT JOIN societes      s   ON d.type_entite='societe'        AND d.id_entite=s.id_societe
    LEFT JOIN artisans      a   ON d.type_entite='artisan'        AND d.id_entite=a.id_artisan
    LEFT JOIN biens         b2  ON d.type_entite='assurance'      AND d.id_entite=b2.id_bien
    LEFT JOIN biens         b3  ON d.type_entite='regularisation' AND d.id_entite=b3.id_bien
    LEFT JOIN gestionnaires ges ON d.type_entite='gestionnaire'   AND d.id_entite=ges.id_gestionnaire
    LEFT JOIN syndics       sy  ON d.type_entite='syndic'         AND d.id_entite=sy.id_syndic
"""

_DOCS_SELECT = _DOCS_COLS + _DOCS_JOINS

_DOCS_DL_SELECT = """
    SELECT 'DL-' || CAST(dl.id_document AS TEXT) AS id_document,
           'locataire'                            AS type_entite,
           dl.id_locataire                        AS id_entite,
           dl.categorie                           AS type_document,
           dl.nom_fichier,
           SUBSTR(dl.date_ajout, 1, 10)           AS date_emission,
           NULL                                   AS date_expiration,
           'Valide'                               AS statut,
           dl.notes,
           dl.chemin_fichier,
           dl.nom_fichier                         AS nom_affiche,
           dl.archive,
           dl.date_archive,
           NULL                                   AS chemin_fichier_absolu,
           NULL                                   AS annee_document,
           NULL                                   AS niveau_exploitation,
           l.identite_complete                    AS libelle_entite,
           NULL                                   AS nom_societe_via_nn,
           COALESCE(NULLIF(SUBSTR(dl.date_ajout, 1, 10), ''),
                    '0000-00-00')                 AS date_ajout_affichee,
           1                                      AS source_dl,
           1                                      AS liaison_directe_resolue,
           0                                      AS nb_biens_lies,
           1                                      AS nb_locataires_lies,
           NULL                                   AS types_liens_biens,
           1                                      AS document_datee,
           NULL                                   AS ocr_disponible
    FROM documents_locataire dl
    LEFT JOIN locataires l ON dl.id_locataire = l.id_locataire
"""

_DOCS_DL_SELECT_FULL = """
    SELECT 'DL-' || CAST(dl.id_document AS TEXT) AS id_document,
           'locataire'                            AS type_entite,
           dl.id_locataire                        AS id_entite,
           dl.categorie                           AS type_document,
           dl.nom_fichier,
           SUBSTR(dl.date_ajout, 1, 10)           AS date_emission,
           NULL                                   AS date_expiration,
           'Valide'                               AS statut,
           dl.notes,
           dl.chemin_fichier,
           dl.nom_fichier                         AS nom_affiche,
           dl.archive,
           dl.date_archive,
           NULL                                   AS chemin_fichier_absolu,
           NULL                                   AS annee_document,
           NULL                                   AS niveau_exploitation,
           l.identite_complete                    AS libelle_entite,
           NULL                                   AS nom_societe_via_nn,
           COALESCE(NULLIF(SUBSTR(dl.date_ajout, 1, 10), ''),
                    '0000-00-00')                 AS date_ajout_affichee,
           1                                      AS source_dl,
           1                                      AS liaison_directe_resolue,
           0                                      AS nb_biens_lies,
           1                                      AS nb_locataires_lies,
           NULL                                   AS types_liens_biens,
           1                                      AS document_datee,
           NULL                                   AS ocr_disponible,
           NULL                                   AS ocr_texte_integral
    FROM documents_locataire dl
    LEFT JOIN locataires l ON dl.id_locataire = l.id_locataire
"""

def _dedoublonner_documents(documents):
    vus = set()
    resultat = []
    for doc in documents:
        id_document = str(doc.get('id_document') or '')
        if id_document and id_document in vus:
            continue
        if id_document:
            vus.add(id_document)
        resultat.append(doc)
    return resultat

MODES_DOCUMENTS_LISTE = (
    'tous',
    'expirants',
    'sans_date',
    'sans_ocr',
    'sans_rattachement',
    'archives',
)

def _normaliser_mode_documents(mode):
    mode_clean = str(mode or '').strip().lower()
    if mode_clean in MODES_DOCUMENTS_LISTE:
        return mode_clean
    return 'tous'

def _clauses_mode_documents(mode: str):
    """Documentation retirée de la version publique."""
    mode_n = _normaliser_mode_documents(mode)
    if mode_n == 'expirants':
        return (
            " AND NULLIF(TRIM(COALESCE(d.date_expiration, '')), '') IS NOT NULL"
            " AND date(SUBSTR(d.date_expiration, 1, 10)) <= date('now', '+60 day')",
            False,
            False,
        )
    if mode_n == 'sans_date':
        return (
            " AND (d.annee_document IS NULL OR TRIM(CAST(d.annee_document AS TEXT)) = '')",
            False,
            False,
        )
    if mode_n == 'sans_ocr':
        return (
            " AND (NULLIF(TRIM(COALESCE(d.date_ocr, '')), '') IS NULL"
            "      OR NULLIF(TRIM(COALESCE(d.ocr_texte_integral, '')), '') IS NULL)",
            False,
            False,
        )
    if mode_n == 'sans_rattachement':
        direct_valide = (
            "((d.type_entite='locataire'      AND l.id_locataire IS NOT NULL)"
            " OR (d.type_entite='bien'        AND b.id_bien IS NOT NULL)"
            " OR (d.type_entite='societe'     AND s.id_societe IS NOT NULL)"
            " OR (d.type_entite='artisan'     AND a.id_artisan IS NOT NULL)"
            " OR (d.type_entite='assurance'   AND b2.id_bien IS NOT NULL)"
            " OR (d.type_entite='regularisation' AND b3.id_bien IS NOT NULL)"
            " OR (d.type_entite='gestionnaire' AND ges.id_gestionnaire IS NOT NULL)"
            " OR (d.type_entite='syndic'      AND sy.id_syndic IS NOT NULL))"
        )
        return (
            " AND NOT ("
            + direct_valide +
            " OR EXISTS (SELECT 1 FROM document_biens db_rf WHERE db_rf.id_document = d.id_document)"
            " OR EXISTS (SELECT 1 FROM document_locataires dl_rf WHERE dl_rf.id_document = d.id_document)"
            " )",
            False,
            False,
        )
    if mode_n == 'archives':
        return ("", False, True)
    return ("", True, False)

def get_documents(type_entite=None, id_entite=None, id_societe=None,
                  inclure_archives=False,
                  limit=None, offset=0,
                  inclure_ocr=False,
                  mode='tous'):
    """Documentation retirée de la version publique."""
    mode_n = _normaliser_mode_documents(mode)
    if mode_n == 'expirants':
        from datetime import timedelta
        from services.validite_dpe import est_dpe_individuel, evaluer_validite_dpe
        horizon = date.today() + timedelta(days=60)
        tous = get_documents(type_entite, id_entite, id_societe,
                             inclure_archives=inclure_archives, mode='tous')
        selection = []
        for doc in tous:
            if est_dpe_individuel(doc):
                if doc.get('source_dl'):
                    selection.append(doc)
                    continue
                validite = evaluer_validite_dpe(doc, date.today())
                if validite['statut'] == 'inconnu' or validite['echeance'] <= horizon:
                    selection.append(doc)
            else:
                try:
                    if date.fromisoformat((doc.get('date_expiration') or '')[:10]) <= horizon:
                        selection.append(doc)
                except ValueError:
                    pass
        return selection[int(offset):int(offset) + int(limit)] if limit is not None else selection
    clause_mode_d, inclure_dl, archives_colonne_only = _clauses_mode_documents(mode_n)

    clause_statut_d = "" if (inclure_archives or archives_colonne_only) else " AND (d.statut IS NULL OR d.statut != 'Archive')"
    clause_archive_d = "d.archive = 1" if archives_colonne_only else "d.archive = 0"

    cols = _DOCS_COLS_FULL if inclure_ocr else _DOCS_COLS_LIGHT
    dl_sel = _DOCS_DL_SELECT_FULL if inclure_ocr else _DOCS_DL_SELECT

    limit_clause = f" LIMIT {int(limit)} OFFSET {int(offset)}" if limit is not None else ""

    if id_societe:
        sql = (cols + _DOCS_JOINS + f"""
            WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d}
              AND (
                (d.type_entite = 'bien'
                 AND d.id_entite IN (SELECT id_bien FROM biens WHERE id_societe=?))
                OR EXISTS (
                    SELECT 1
                      FROM document_biens db_soc
                      JOIN biens b_soc ON b_soc.id_bien = db_soc.id_bien
                     WHERE db_soc.id_document = d.id_document
                       AND b_soc.id_societe = ?)
                OR (d.type_entite = 'locataire'
                    AND d.id_entite IN (
                        SELECT id_locataire FROM locataires
                        WHERE id_bien_affecte IN (SELECT id_bien FROM biens WHERE id_societe=?)))
                OR EXISTS (
                    SELECT 1
                      FROM document_locataires dl_soc
                      JOIN locataires l_soc ON l_soc.id_locataire = dl_soc.id_locataire
                      JOIN biens b_loc_soc ON b_loc_soc.id_bien = l_soc.id_bien_affecte
                     WHERE dl_soc.id_document = d.id_document
                       AND b_loc_soc.id_societe = ?)
                OR (d.type_entite = 'societe' AND d.id_entite = ?)
                OR (d.type_entite IN ('assurance','regularisation')
                    AND d.id_entite IN (SELECT id_bien FROM biens WHERE id_societe=?))
              )
        """)
        params = [
            id_societe, id_societe, id_societe, id_societe,
            id_societe, id_societe,
        ]
        if inclure_dl and not archives_colonne_only:
            sql += (
                " UNION ALL "
                + dl_sel
                + """
                    WHERE dl.archive = 0
                      AND dl.id_locataire IN (
                          SELECT id_locataire FROM locataires
                          WHERE id_bien_affecte IN (SELECT id_bien FROM biens WHERE id_societe=?))
                """
            )
            params.append(id_societe)
        sql += " ORDER BY date_ajout_affichee DESC, date_emission DESC" + limit_clause
        return fetchall(sql, tuple(params))

    if type_entite and id_entite:
        sql = (cols + _DOCS_JOINS +
               f" WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d} AND d.type_entite=? AND d.id_entite=? ORDER BY d.date_emission DESC")
        docs = fetchall(sql, (type_entite, id_entite))

        if type_entite == 'locataire' and inclure_dl and not archives_colonne_only:
            docs_nn = fetchall(
                cols + _DOCS_JOINS + f"""
                    JOIN document_locataires dl_filtre
                      ON dl_filtre.id_document = d.id_document
                    WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d}
                      AND dl_filtre.id_locataire=?
                    ORDER BY d.date_emission DESC
                """,
                (id_entite,))
            dl = fetchall(
                dl_sel + " WHERE dl.archive=0 AND dl.id_locataire=? ORDER BY dl.date_ajout DESC",
                (id_entite,))
            docs = _dedoublonner_documents(list(docs) + list(docs_nn) + list(dl))

        if limit is not None:
            docs = list(docs)[int(offset):int(offset) + int(limit)]
        return docs

    if type_entite:
        sql = (cols + _DOCS_JOINS +
               f" WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d} AND d.type_entite=? ORDER BY d.date_emission DESC")
        docs = list(fetchall(sql, (type_entite,)))

        if type_entite == 'locataire' and inclure_dl and not archives_colonne_only:
            dl = fetchall(dl_sel + " WHERE dl.archive=0 ORDER BY dl.date_ajout DESC")
            docs = docs + list(dl)
        if limit is not None:
            docs = docs[int(offset):int(offset) + int(limit)]
        return docs

    sql = cols + _DOCS_JOINS + f" WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d}"
    if inclure_dl and not archives_colonne_only:
        sql += " UNION ALL " + dl_sel + " WHERE dl.archive=0"
    sql += " ORDER BY date_ajout_affichee DESC, date_emission DESC" + limit_clause
    return fetchall(sql)

def count_documents(type_entite=None, id_entite=None, id_societe=None,
                    inclure_archives=False,
                    mode='tous'):
    """Documentation retirée de la version publique."""
    mode_n = _normaliser_mode_documents(mode)
    if mode_n == 'expirants':
        return len(get_documents(type_entite, id_entite, id_societe,
                                 inclure_archives=inclure_archives, mode='expirants'))
    clause_mode_d, inclure_dl, archives_colonne_only = _clauses_mode_documents(mode_n)
    if mode_n == 'sans_rattachement':
        clause_mode_d = (
            " AND NOT ("
            "    ((d.type_entite='locataire' AND EXISTS (SELECT 1 FROM locataires l_rf WHERE l_rf.id_locataire = d.id_entite))"
            "  OR (d.type_entite='bien' AND EXISTS (SELECT 1 FROM biens b_rf WHERE b_rf.id_bien = d.id_entite))"
            "  OR (d.type_entite='societe' AND EXISTS (SELECT 1 FROM societes s_rf WHERE s_rf.id_societe = d.id_entite))"
            "  OR (d.type_entite='artisan' AND EXISTS (SELECT 1 FROM artisans a_rf WHERE a_rf.id_artisan = d.id_entite))"
            "  OR (d.type_entite='assurance' AND EXISTS (SELECT 1 FROM biens b2_rf WHERE b2_rf.id_bien = d.id_entite))"
            "  OR (d.type_entite='regularisation' AND EXISTS (SELECT 1 FROM biens b3_rf WHERE b3_rf.id_bien = d.id_entite))"
            "  OR (d.type_entite='gestionnaire' AND EXISTS (SELECT 1 FROM gestionnaires g_rf WHERE g_rf.id_gestionnaire = d.id_entite))"
            "  OR (d.type_entite='syndic' AND EXISTS (SELECT 1 FROM syndics sy_rf WHERE sy_rf.id_syndic = d.id_entite)))"
            " OR EXISTS (SELECT 1 FROM document_biens db_rf WHERE db_rf.id_document = d.id_document)"
            " OR EXISTS (SELECT 1 FROM document_locataires dl_rf WHERE dl_rf.id_document = d.id_document)"
            " )"
        )
    clause_statut_d = "" if (inclure_archives or archives_colonne_only) else " AND (d.statut IS NULL OR d.statut != 'Archive')"
    clause_archive_d = "d.archive = 1" if archives_colonne_only else "d.archive = 0"

    def _row_count(row):
        """Documentation retirée de la version publique."""
        if row is None:
            return 0

        return next(iter(row.values()), 0)

    if id_societe:
        sql = (
            "SELECT COUNT(*) FROM documents d"
            f" WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d}"
            "  AND ("
            "    (d.type_entite = 'bien' AND d.id_entite IN (SELECT id_bien FROM biens WHERE id_societe=?))"
            "    OR EXISTS ("
            "        SELECT 1 FROM document_biens db_soc"
            "        JOIN biens b_soc ON b_soc.id_bien = db_soc.id_bien"
            "        WHERE db_soc.id_document = d.id_document AND b_soc.id_societe=?)"
            "    OR (d.type_entite = 'locataire' AND d.id_entite IN ("
            "        SELECT id_locataire FROM locataires WHERE id_bien_affecte IN (SELECT id_bien FROM biens WHERE id_societe=?)))"
            "    OR EXISTS ("
            "        SELECT 1 FROM document_locataires dl_soc"
            "        JOIN locataires l_soc ON l_soc.id_locataire = dl_soc.id_locataire"
            "        JOIN biens b_loc_soc ON b_loc_soc.id_bien = l_soc.id_bien_affecte"
            "        WHERE dl_soc.id_document = d.id_document AND b_loc_soc.id_societe=?)"
            "    OR (d.type_entite = 'societe' AND d.id_entite = ?)"
            "    OR (d.type_entite IN ('assurance','regularisation')"
            "        AND d.id_entite IN (SELECT id_bien FROM biens WHERE id_societe=?))"
            "  )"
        )
        total = _row_count(fetchone(sql, (
            id_societe, id_societe, id_societe, id_societe,
            id_societe, id_societe,
        )))
        if inclure_dl and not archives_colonne_only:
            sql_dl = (
                "SELECT COUNT(*) FROM documents_locataire dl"
                " WHERE dl.archive = 0"
                "  AND dl.id_locataire IN ("
                "    SELECT id_locataire FROM locataires"
                "    WHERE id_bien_affecte IN (SELECT id_bien FROM biens WHERE id_societe=?))"
            )
            total += _row_count(fetchone(sql_dl, (id_societe,)))
        return total

    if type_entite and id_entite:
        n_dl = 0
        if type_entite == 'locataire':
            n_docs = _row_count(fetchone(
                f"""SELECT COUNT(DISTINCT d.id_document)
                      FROM documents d
                      LEFT JOIN document_locataires dl_filtre
                        ON dl_filtre.id_document = d.id_document
                     WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d}
                       AND ((d.type_entite=? AND d.id_entite=?)
                            OR dl_filtre.id_locataire=?)""",
                (type_entite, id_entite, id_entite)))
            if inclure_dl and not archives_colonne_only:
                n_dl = _row_count(fetchone(
                    "SELECT COUNT(*) FROM documents_locataire dl WHERE dl.archive=0 AND dl.id_locataire=?",
                    (id_entite,)))
        else:
            n_docs = _row_count(fetchone(
                f"SELECT COUNT(*) FROM documents d WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d} AND d.type_entite=? AND d.id_entite=?",
                (type_entite, id_entite)))
        return n_docs + n_dl

    if type_entite:
        n_docs = _row_count(fetchone(
            f"SELECT COUNT(*) FROM documents d WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d} AND d.type_entite=?",
            (type_entite,)))
        n_dl = 0
        if type_entite == 'locataire' and inclure_dl and not archives_colonne_only:
            n_dl = _row_count(fetchone(
                "SELECT COUNT(*) FROM documents_locataire dl WHERE dl.archive=0"))
        return n_docs + n_dl

    n_docs = _row_count(fetchone(
        f"SELECT COUNT(*) FROM documents d WHERE {clause_archive_d}{clause_statut_d}{clause_mode_d}"))
    n_dl = 0
    if inclure_dl and not archives_colonne_only:
        n_dl = _row_count(fetchone(
            "SELECT COUNT(*) FROM documents_locataire dl WHERE dl.archive=0"))
    return n_docs + n_dl

def get_document(id_document, inclure_ocr=True):
    """Documentation retirée de la version publique."""
    if inclure_ocr:
        return fetchone("SELECT * FROM documents WHERE id_document=?", (id_document,))
    return fetchone(
        """SELECT id_document, type_entite, id_entite, type_document,
                  nom_fichier, date_emission, date_expiration, statut, notes,
                  chemin_fichier, nom_affiche, archive, date_archive,
                  chemin_fichier_absolu, hash_md5, niveau_exploitation,
                  score_classification, type_document_sous_type, annee_document,
                  montant_cents, numero_piece, date_indexation, date_ocr
             FROM documents WHERE id_document=?""",
        (id_document,)
    )

def get_document_par_hash_md5(hash_md5: str):
    """Documentation retirée de la version publique."""
    if not hash_md5:
        return None
    return fetchone(
        """SELECT * FROM documents
            WHERE hash_md5 = ?
              AND (archive = 0 OR archive IS NULL)
            LIMIT 1""",
        (hash_md5,)
    )

CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT = {
    'identification':  ('piece_identite',                  ''),
    'co_titulaire':    ('piece_identite',                  'co-titulaire'),
    'bail':            ('bail',                            ''),
    'finances':        ('autre',                           'ressources / fiscal'),
    'garant':          ('autre',                           'garant / caution'),
    'assurance':       ('attestation_assurance_locataire', ''),
    'conge':           ('autre',                           'conge'),
}

def mapper_categorie_locataire_vers_type_document(categorie):
    """Documentation retirée de la version publique."""
    if categorie in CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT:
        return CATEGORIE_LOCATAIRE_TO_TYPE_DOCUMENT[categorie]
    return ('autre', f"categorie inconnue: {categorie}")

def _normaliser_biens_lies(biens_lies) -> set:
    biens = set()
    for entree in biens_lies or []:
        if isinstance(entree, (tuple, list)) and entree:
            valeur = entree[0]
        else:
            valeur = entree
        valeur = (str(valeur or '')).strip()
        if valeur:
            biens.add(valeur)
    return biens

def _biens_document_pour_validation(id_document: str, biens_lies=None) -> set:
    if biens_lies is not None:
        return _normaliser_biens_lies(biens_lies)
    biens = {
        row['id_bien']
        for row in fetchall(
            "SELECT id_bien FROM document_biens WHERE id_document = ?",
            (id_document,),
        )
        if row.get('id_bien')
    }
    doc = fetchone(
        "SELECT type_entite, id_entite FROM documents WHERE id_document = ?",
        (id_document,),
    )
    if doc and doc.get('type_entite') in ('bien', 'assurance', 'regularisation'):
        id_entite = (doc.get('id_entite') or '').strip()
        if id_entite:
            biens.add(id_entite)
    return biens

def _normaliser_type_document_simple(type_document: str) -> str:
    return " ".join(
        str(type_document or "")
        .strip()
        .lower()
        .replace("_", " ")
        .replace("-", " ")
        .split()
    )

def _est_document_bail_actif(type_document: str) -> bool:
    type_norm = _normaliser_type_document_simple(type_document)
    return type_norm in ("bail", "contrat de bail")

def _est_attestation_assurance_locataire(type_document: str) -> bool:
    type_norm = _normaliser_type_document_simple(type_document)
    return "attestation" in type_norm and "assurance" in type_norm

def _document_est_visible_metier(statut: str = "Valide", archive=0) -> bool:
    return str(archive or 0) not in ("1", "True", "true") and (statut or "Valide") != "Archive"

def _date_iso_yyyy_mm_dd(valeur: str) -> str:
    valeur = (valeur or "").strip()[:10]
    if not valeur:
        return ""
    try:
        date.fromisoformat(valeur)
    except (TypeError, ValueError):
        return ""
    return valeur

def valider_document_bail_unique_locataire(
    id_document: str,
    id_locataire: str,
    type_document: str = None,
    statut: str = "Valide",
    archive=0,
) -> None:
    """Documentation retirée de la version publique."""
    if not id_document or not id_locataire or id_locataire == 'general':
        return
    if not _document_est_visible_metier(statut, archive):
        return
    if not _est_document_bail_actif(type_document):
        return

    existant = fetchone(
        """SELECT d.id_document, d.nom_affiche, d.nom_fichier
             FROM documents d
             LEFT JOIN document_locataires dl
               ON dl.id_document = d.id_document
            WHERE d.id_document != ?
              AND (d.archive = 0 OR d.archive IS NULL)
              AND (d.statut IS NULL OR d.statut != 'Archive')
              AND LOWER(REPLACE(COALESCE(d.type_document, ''), '_', ' '))
                    IN ('bail', 'contrat de bail')
              AND (
                    (d.type_entite = 'locataire' AND d.id_entite = ?)
                    OR dl.id_locataire = ?
                  )
            LIMIT 1""",
        (id_document, id_locataire, id_locataire),
    )
    if existant:
        nom = existant.get("nom_affiche") or existant.get("nom_fichier") or existant["id_document"]
        raise RefusMetier(
            "Un bail valide existe deja pour ce locataire "
            f"({nom}). Archivez-le avant d'en valider un autre."
        )

def synchroniser_attestation_assurance_locataire(
    id_document: str,
    id_locataires=None,
) -> int:
    """Documentation retirée de la version publique."""
    doc = fetchone(
        """SELECT id_document, type_document, type_entite, id_entite,
                  date_emission, date_expiration, statut, archive
             FROM documents
            WHERE id_document = ?""",
        (id_document,),
    )
    if not doc:
        return 0
    if not _document_est_visible_metier(doc.get("statut"), doc.get("archive")):
        return 0
    if not _est_attestation_assurance_locataire(doc.get("type_document")):
        return 0

    date_attestation = _date_iso_yyyy_mm_dd(doc.get("date_emission"))
    date_fin = _date_iso_yyyy_mm_dd(doc.get("date_expiration"))
    if date_attestation and date_fin and date_fin < date_attestation:
        date_fin = ""

    locataires = {
        str(id_loc or "").strip()
        for id_loc in (id_locataires or [])
        if str(id_loc or "").strip()
    }
    if doc.get("type_entite") == "locataire" and doc.get("id_entite"):
        locataires.add(str(doc["id_entite"]).strip())
    locataires.update(
        row["id_locataire"]
        for row in fetchall(
            "SELECT id_locataire FROM document_locataires WHERE id_document = ?",
            (id_document,),
        )
        if row.get("id_locataire")
    )
    if not locataires:
        return 0

    nb = 0
    with get_db_context(commit=True) as conn:
        for id_locataire in locataires:
            loc = conn.execute(
                """SELECT assurance_attestation_ok, date_attestation_assurance,
                          assurance_date_fin
                     FROM locataires
                    WHERE id_locataire = ?""",
                (id_locataire,),
            ).fetchone()
            if not loc:
                continue

            updates = {"assurance_attestation_ok": 1}
            current_attestation = (loc["date_attestation_assurance"] or "").strip()
            if date_attestation and (not current_attestation or current_attestation < date_attestation):
                updates["date_attestation_assurance"] = date_attestation

            current_fin = (loc["assurance_date_fin"] or "").strip()
            if date_fin and (not current_fin or current_fin < date_fin):
                updates["assurance_date_fin"] = date_fin

            set_clause = ", ".join(f"{col}=?" for col in updates)
            params = list(updates.values()) + [id_locataire]
            conn.execute(
                f"UPDATE locataires SET {set_clause} WHERE id_locataire=?",
                params,
            )
            nb += 1
    return nb

def dater_la_derniere_attestation(id_locataire, ancienne, nouvelle) -> bool:
    """Documentation retirée de la version publique."""
    ancienne, nouvelle = _date_iso_yyyy_mm_dd(ancienne), _date_iso_yyyy_mm_dd(nouvelle)
    if not nouvelle or nouvelle == ancienne:
        return False
    with get_db_context(commit=True) as conn:
        piece = conn.execute(
            """SELECT d.id_document, d.date_emission, d.date_expiration, d.date_indexation
                 FROM documents d JOIN document_locataires dl ON dl.id_document = d.id_document
                WHERE dl.id_locataire = ? AND d.type_document = 'attestation_assurance_locataire'
                  AND COALESCE(d.archive, 0) = 0 AND COALESCE(d.statut, '') NOT IN ('Archive', 'Archivé')
                ORDER BY d.date_indexation DESC, d.rowid DESC LIMIT 1""", (id_locataire,)).fetchone()
        if (piece is None or (piece["date_expiration"] or "").strip()
                or _date_iso_yyyy_mm_dd(piece["date_emission"]) != ancienne
                or (piece["date_indexation"] or "")[:10] < nouvelle):
            return False
        conn.execute("UPDATE documents SET date_emission = ? WHERE id_document = ?", (nouvelle, piece["id_document"]))
    return True

def valider_liaison_document_locataire(
    id_document: str,
    id_locataire: str,
    biens_lies=None,
) -> None:
    """Documentation retirée de la version publique."""
    if not id_document or not id_locataire:
        raise ValueError("id_document et id_locataire sont obligatoires")
    locataire = fetchone(
        "SELECT id_locataire, id_bien_affecte FROM locataires WHERE id_locataire = ?",
        (id_locataire,),
    )
    if not locataire:
        raise RefusMetier("Locataire introuvable")
    biens_document = _biens_document_pour_validation(id_document, biens_lies)
    doc = fetchone(
        "SELECT type_document, statut, archive FROM documents WHERE id_document = ?",
        (id_document,),
    )
    if not biens_document:
        if doc:
            valider_document_bail_unique_locataire(
                id_document,
                id_locataire,
                type_document=doc.get("type_document"),
                statut=doc.get("statut") or "Valide",
                archive=doc.get("archive") or 0,
            )
        return
    id_bien_locataire = (locataire.get('id_bien_affecte') or '').strip()
    if id_bien_locataire not in biens_document:
        raise RefusMetier(
            "Rattachement refuse : le locataire n'appartient a aucun bien lie au document."
        )
    if doc:
        valider_document_bail_unique_locataire(
            id_document,
            id_locataire,
            type_document=doc.get("type_document"),
            statut=doc.get("statut") or "Valide",
            archive=doc.get("archive") or 0,
        )

def lier_document_a_bien(id_document: str, id_bien: str, type_lien: str = 'direct') -> None:
    """Documentation retirée de la version publique."""
    if not id_document or not id_bien:
        raise ValueError("id_document et id_bien sont obligatoires")
    type_lien_clean = (type_lien or 'direct').strip() or 'direct'
    with get_db_context(commit=True) as conn:
        conn.execute(
            """INSERT OR IGNORE INTO document_biens (id_document, id_bien, type_lien)
                   VALUES (?, ?, ?)""",
            (id_document, id_bien, type_lien_clean)
        )

def lier_document_a_locataire(
    id_document: str, id_locataire: str, biens_lies=None, ignorer_validation: bool = False,
) -> None:
    """Documentation retirée de la version publique."""
    if not id_document or not id_locataire:
        raise ValueError("id_document et id_locataire sont obligatoires")
    if not ignorer_validation:
        valider_liaison_document_locataire(id_document, id_locataire, biens_lies=biens_lies)
    with get_db_context(commit=True) as conn:
        conn.execute(
            """INSERT OR IGNORE INTO document_locataires (id_document, id_locataire)
                   VALUES (?, ?)""",
            (id_document, id_locataire)
        )
    synchroniser_attestation_assurance_locataire(id_document, [id_locataire])

def delier_document_de_bien(id_document: str, id_bien: str) -> None:
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute(
            "DELETE FROM document_biens WHERE id_document=? AND id_bien=?",
            (id_document, id_bien)
        )

def delier_document_de_locataire(id_document: str, id_locataire: str) -> None:
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute(
            "DELETE FROM document_locataires WHERE id_document=? AND id_locataire=?",
            (id_document, id_locataire)
        )

def get_documents_par_bien(id_bien: str, inclure_archives: bool = False) -> list:
    """Documentation retirée de la version publique."""
    clause_statut = "" if inclure_archives else " AND (d.statut IS NULL OR d.statut != 'Archive')"
    return fetchall(
        f"""SELECT d.*, db.type_lien, 'document_biens' AS origine_relation
             FROM documents d
             JOIN document_biens db ON db.id_document = d.id_document
            WHERE db.id_bien = ?
              AND (d.archive = 0 OR d.archive IS NULL)
              {clause_statut}
            ORDER BY d.date_emission DESC, d.id_document""",
        (id_bien,)
    )

def get_documents_par_locataire(id_locataire: str, inclure_archives: bool = False) -> list:
    """Documentation retirée de la version publique."""
    clause_statut = "" if inclure_archives else " AND (d.statut IS NULL OR d.statut != 'Archive')"
    clause_archive_dl = "" if inclure_archives else " AND COALESCE(dl2.archive, 0) = 0"
    sql_principal = f"""
        SELECT d.id_document, d.type_entite, d.id_entite, d.type_document,
               d.nom_fichier, d.date_emission, d.date_expiration, d.statut,
               d.notes, d.chemin_fichier, d.nom_affiche, d.archive,
               d.date_archive, d.chemin_fichier_absolu, d.hash_md5,
               d.niveau_exploitation, d.annee_document, d.montant_cents,
               d.numero_piece, d.date_indexation,
               'document_locataires' AS origine_relation,
               0 AS source_dl
          FROM documents d
          JOIN document_locataires dl ON dl.id_document = d.id_document
         WHERE dl.id_locataire = ?
           AND (d.archive = 0 OR d.archive IS NULL)
           {clause_statut}

        UNION

        SELECT d.id_document, d.type_entite, d.id_entite, d.type_document,
               d.nom_fichier, d.date_emission, d.date_expiration, d.statut,
               d.notes, d.chemin_fichier, d.nom_affiche, d.archive,
               d.date_archive, d.chemin_fichier_absolu, d.hash_md5,
               d.niveau_exploitation, d.annee_document, d.montant_cents,
               d.numero_piece, d.date_indexation,
               'locataire_direct' AS origine_relation,
               0 AS source_dl
          FROM documents d
         WHERE d.type_entite = 'locataire'
           AND d.id_entite = ?
           AND (d.archive = 0 OR d.archive IS NULL)
           {clause_statut}

        UNION ALL

        SELECT 'DL-' || CAST(dl2.id_document AS TEXT) AS id_document,
               'locataire'                            AS type_entite,
               dl2.id_locataire                       AS id_entite,
               dl2.categorie                          AS type_document,
               dl2.nom_fichier,
               SUBSTR(dl2.date_ajout, 1, 10)          AS date_emission,
               NULL                                   AS date_expiration,
               'Valide'                               AS statut,
               dl2.notes,
               dl2.chemin_fichier,
               dl2.nom_fichier                        AS nom_affiche,
               dl2.archive,
               dl2.date_archive,
               NULL                                   AS chemin_fichier_absolu,
               NULL                                   AS hash_md5,
               NULL                                   AS niveau_exploitation,
               NULL                                   AS annee_document,
               NULL                                   AS montant_cents,
               NULL                                   AS numero_piece,
               NULL                                   AS date_indexation,
               'documents_locataire_legacy'           AS origine_relation,
               1                                      AS source_dl
         FROM documents_locataire dl2
         WHERE dl2.id_locataire = ?
           {clause_archive_dl}

         ORDER BY date_emission DESC, id_document
    """
    return _dedoublonner_documents(fetchall(sql_principal, (id_locataire, id_locataire, id_locataire)))

def get_biens_par_document(id_document: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """SELECT b.id_bien, b.adresse_complete, b.type_lot, b.id_societe, db.type_lien
             FROM biens b
             JOIN document_biens db ON db.id_bien = b.id_bien
            WHERE db.id_document = ?
              AND (b.archive = 0 OR b.archive IS NULL)
            ORDER BY b.id_bien""",
        (id_document,)
    )

def get_locataires_par_document(id_document: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """SELECT l.id_locataire, l.identite_complete, l.id_bien_affecte
             FROM locataires l
             JOIN document_locataires dl ON dl.id_locataire = l.id_locataire
            WHERE dl.id_document = ?
              AND (l.archive = 0 OR l.archive IS NULL)
            ORDER BY l.id_locataire""",
        (id_document,)
    )

TYPES_DOCS_ORPHELINS_LOCATAIRE = (
    'bail',
    'quittance_loyer',
    'etat_des_lieux_entree',
    'etat_des_lieux_sortie',
    'caution',
    'courrier_contentieux',
)

def get_documents_orphelins_locataire_pour_bien(id_bien: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """SELECT d.*
             FROM documents d
             JOIN document_biens db ON db.id_document = d.id_document
             LEFT JOIN document_locataires dl ON dl.id_document = d.id_document
            WHERE db.id_bien = ?
              AND dl.id_locataire IS NULL
              AND d.type_document IN ('bail','quittance_loyer',
                                      'etat_des_lieux_entree','etat_des_lieux_sortie',
                                      'caution','courrier_contentieux')
              AND (d.archive = 0 OR d.archive IS NULL)
            ORDER BY d.annee_document DESC, d.date_emission DESC, d.id_document""",
        (id_bien,)
    )

def get_documents_orphelins_bien_pour_locataire(id_locataire: str) -> list:
    """Documentation retirée de la version publique."""
    return fetchall(
        """SELECT DISTINCT d.*
             FROM documents d
             JOIN document_biens db ON db.id_document = d.id_document
             JOIN locataires l ON l.id_bien_affecte = db.id_bien
             LEFT JOIN document_locataires dl ON dl.id_document = d.id_document
            WHERE l.id_locataire = ?
              AND dl.id_locataire IS NULL
              AND d.type_document IN ('bail','quittance_loyer',
                                      'etat_des_lieux_entree','etat_des_lieux_sortie',
                                      'caution','courrier_contentieux')
              AND (d.archive = 0 OR d.archive IS NULL)
            ORDER BY d.annee_document DESC, d.date_emission DESC, d.id_document""",
        (id_locataire,)
    )

def _valider_document_enrichi(
    id_document: str,
    type_entite: str,
    id_entite: str,
    type_document: str,
    statut: str,
    biens_lies,
    locataires_lies,
) -> None:
    """Documentation retirée de la version publique."""
    if not id_document:
        raise ValueError("id_document est obligatoire")
    if locataires_lies:
        biens_validation = biens_lies
        if biens_validation is None and type_entite in ('bien', 'assurance', 'regularisation') and id_entite:
            biens_validation = [id_entite]
        for id_loc in locataires_lies:
            valider_document_bail_unique_locataire(
                id_document,
                id_loc,
                type_document=type_document,
                statut=statut,
                archive=0,
            )
            valider_liaison_document_locataire(
                id_document, id_loc, biens_lies=biens_validation,
            )
    if type_entite == 'locataire' and id_entite:
        valider_document_bail_unique_locataire(
            id_document,
            id_entite,
            type_document=type_document,
            statut=statut,
            archive=0,
        )

def _preparer_document_enrichi(date_indexation: str = '') -> str:
    """Documentation retirée de la version publique."""
    from datetime import datetime as _dt
    if not date_indexation:
        return _dt.now().strftime('%Y-%m-%dT%H:%M:%S')
    return date_indexation

def _ecrire_document_enrichi(
    id_document: str,
    type_entite: str,
    id_entite: str,
    type_document: str,
    nom_fichier: str,
    date_emission: str,
    date_expiration: str,
    statut: str,
    notes: str,
    chemin_fichier: str,
    nom_affiche: str,
    chemin_fichier_absolu: str,
    hash_md5: str,
    niveau_exploitation: str,
    ocr_texte_integral: str,
    score_classification,
    type_document_sous_type: str,
    annee_document,
    montant_cents,
    numero_piece: str,
    date_indexation: str,
    biens_lies,
    locataires_lies,
) -> str:
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute(
            """INSERT INTO documents (
                    id_document, type_entite, id_entite, type_document,
                    nom_fichier, date_emission, date_expiration, statut, notes,
                    chemin_fichier, nom_affiche,
                    chemin_fichier_absolu, hash_md5, niveau_exploitation,
                    ocr_texte_integral, score_classification,
                    type_document_sous_type, annee_document, montant_cents,
                    numero_piece, date_indexation
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                id_document, type_entite, id_entite, type_document,
                nom_fichier, date_emission, date_expiration, statut, notes,
                chemin_fichier, nom_affiche,
                chemin_fichier_absolu, hash_md5, niveau_exploitation,
                ocr_texte_integral, score_classification,
                type_document_sous_type, annee_document, montant_cents,
                numero_piece, date_indexation,
            )
        )

    if biens_lies:
        for entree in biens_lies:
            if isinstance(entree, (tuple, list)) and len(entree) >= 2:
                lier_document_a_bien(id_document, entree[0], entree[1])
            else:
                lier_document_a_bien(id_document, entree)
    if locataires_lies:
        for id_loc in locataires_lies:

            lier_document_a_locataire(
                id_document, id_loc, biens_lies=biens_lies, ignorer_validation=True,
            )
    synchroniser_attestation_assurance_locataire(id_document, locataires_lies)

    return id_document

def ajouter_document_enrichi(
    id_document: str,
    type_entite: str = '',
    id_entite: str = '',
    type_document: str = '',
    nom_fichier: str = '',
    date_emission: str = '',
    date_expiration: str = '',
    statut: str = 'Valide',
    notes: str = '',
    chemin_fichier: str = '',
    nom_affiche: str = '',

    chemin_fichier_absolu: str = '',
    hash_md5: str = '',
    niveau_exploitation: str = 'indetermine',
    ocr_texte_integral: str = '',
    score_classification=None,
    type_document_sous_type: str = '',
    annee_document=None,
    montant_cents=None,
    numero_piece: str = '',
    date_indexation: str = '',

    biens_lies=None,
    locataires_lies=None,
) -> str:
    """Documentation retirée de la version publique."""
    _valider_document_enrichi(
        id_document=id_document,
        type_entite=type_entite,
        id_entite=id_entite,
        type_document=type_document,
        statut=statut,
        biens_lies=biens_lies,
        locataires_lies=locataires_lies,
    )
    date_indexation = _preparer_document_enrichi(date_indexation=date_indexation)
    return _ecrire_document_enrichi(
        id_document=id_document,
        type_entite=type_entite,
        id_entite=id_entite,
        type_document=type_document,
        nom_fichier=nom_fichier,
        date_emission=date_emission,
        date_expiration=date_expiration,
        statut=statut,
        notes=notes,
        chemin_fichier=chemin_fichier,
        nom_affiche=nom_affiche,
        chemin_fichier_absolu=chemin_fichier_absolu,
        hash_md5=hash_md5,
        niveau_exploitation=niveau_exploitation,
        ocr_texte_integral=ocr_texte_integral,
        score_classification=score_classification,
        type_document_sous_type=type_document_sous_type,
        annee_document=annee_document,
        montant_cents=montant_cents,
        numero_piece=numero_piece,
        date_indexation=date_indexation,
        biens_lies=biens_lies,
        locataires_lies=locataires_lies,
    )

NATURES_DOCUMENT_GENERE = {
    'quittance': 'Quittances de loyer',
    'recu': 'Reçu',
    'avis': "Avis d'échéance",
    'revision': 'Lettre de révision',
    'relance': 'Relance',
    'restitution': 'Restitution du dépôt',
    'facture': 'Facture de loyer',
}

_TITRES_DOCUMENT_GENERE = {
    'quittance': 'Quittance de loyer',
    'recu': 'Reçu de paiement partiel',
    'avis': "Avis d'échéance",
    'revision': 'Lettre de révision',
    'relance': 'Relance',
    'restitution': 'Restitution du dépôt',
    'facture': 'Facture de loyer',
}

_ERREUR_NON_RANGE = "document non rangé : à refaire"
_ERREUR_PAS_CHEZ_LE_BIEN = "document rangé, mais pas encore chez le bien : téléchargez-le de nouveau"
_ERREUR_PERIODE = "période illisible"

_RE_DATES_PDF = re.compile(rb"/(?:CreationDate|ModDate)\s*\(D:[0-9+\-Z']{4,30}\)")
_RE_ID_PDF = re.compile(rb"/ID\s*\[\s*<[0-9A-Fa-f]{0,128}>\s*<[0-9A-Fa-f]{0,128}>\s*\]")

def _resultat_document_genere(id_document=None, nouveau=False, chemin=None, erreur=None):
    return {'id_document': id_document, 'nouveau': nouveau, 'chemin': chemin, 'erreur': erreur}

def _lire_periode_document(periode):
    """Documentation retirée de la version publique."""
    if not isinstance(periode, str) or not re.match(r'20[0-9]{2}|2100', periode):
        return None
    if re.fullmatch(r'[0-9]{4}', periode):
        return int(periode), f'année {periode}'
    trimestre = re.fullmatch(r'([0-9]{4})-T([1-4])', periode)
    if trimestre:
        annee, rang = trimestre.groups()
        return int(annee), f"{'1er' if rang == '1' else rang + 'e'} trimestre {annee}"
    if re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', periode):
        from db.quittances_presentation import mois_en_lettres
        return int(periode[:4]), mois_en_lettres(periode)
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', periode):
        try:
            jour = date.fromisoformat(periode)
        except ValueError:
            return None
        return jour.year, f'{periode[8:]}/{periode[5:7]}/{periode[:4]}'
    return None

def _octets_sans_horodatage(pdf: bytes) -> bytes:
    return _RE_ID_PDF.sub(b'', _RE_DATES_PDF.sub(b'', pdf))

def _versions_de_la_serie(prefixe):
    """Documentation retirée de la version publique."""

    lignes = fetchall(
        "SELECT id_document, chemin_fichier, archive FROM documents WHERE substr(id_document, 1, ?) = ?",
        (len(prefixe), prefixe))
    plus_grand, numero_actif, derniere = 0, 0, None
    for ligne in lignes:
        fin = ligne['id_document'][len(prefixe):]
        if not re.fullmatch(r'[0-9]+', fin):
            continue
        numero = int(fin)
        plus_grand = max(plus_grand, numero)
        if not ligne['archive'] and numero > numero_actif:
            numero_actif, derniere = numero, ligne
    return plus_grand, derniere

def _meme_document(racine, chemin_rel, pdf_bytes) -> bool:
    """Documentation retirée de la version publique."""
    chemin = os.path.realpath(os.path.join(racine, chemin_rel or ''))
    if not chemin.startswith(racine + os.sep):
        return False
    try:
        with open(chemin, 'rb') as f:
            range_avant = f.read()
    except OSError:
        return False
    return _octets_sans_horodatage(range_avant) == _octets_sans_horodatage(pdf_bytes)

def _document_deja_range(id_document, chemin_rel, id_bien):
    """Documentation retirée de la version publique."""
    try:
        if id_bien and not fetchone(
                "SELECT 1 FROM document_biens WHERE id_document = ? LIMIT 1", (id_document,)):
            lier_document_a_bien(id_document, id_bien)
    except Exception as exc:
        logging.error("Document généré : lien vers le bien impossible", exc_info=exc)
        return _resultat_document_genere(id_document, False, chemin_rel, _ERREUR_PAS_CHEZ_LE_BIEN)
    return _resultat_document_genere(id_document, False, chemin_rel)

def _retirer_fichier_genere(chemin):
    try:
        os.remove(chemin)
    except OSError as exc:
        logging.error("Document généré : fichier non retiré", exc_info=exc)

def _ecrire_fichier_genere(chemin_abs, pdf_bytes):
    """Documentation retirée de la version publique."""
    dossier = os.path.dirname(chemin_abs)
    try:
        os.makedirs(dossier, exist_ok=True)
        if os.path.exists(chemin_abs):

            with open(chemin_abs, 'rb') as f:
                return False if f.read() == pdf_bytes else None

        provisoire = os.path.join(dossier, f".{uuid.uuid4().hex[:12]}.tmp")
        try:
            with open(provisoire, 'xb') as f:
                f.write(pdf_bytes)
            os.replace(provisoire, chemin_abs)
        finally:
            if os.path.exists(provisoire):
                _retirer_fichier_genere(provisoire)
        return True
    except OSError as exc:
        logging.error("Document généré : écriture du fichier impossible", exc_info=exc)
        return None

def _fichier_range_present(racine, id_document, chemin_rel, pdf_bytes) -> bool:
    """Documentation retirée de la version publique."""
    if not id_document.startswith('docgen-'):
        return True
    chemin = os.path.realpath(os.path.join(racine, chemin_rel or ''))
    if not chemin.startswith(racine + os.sep):
        return False
    return _ecrire_fichier_genere(chemin, pdf_bytes) is not None

def _apres_echec_de_la_ligne(id_document, empreinte, chemin_rel, chemin_ecrit):
    """Documentation retirée de la version publique."""
    try:
        ligne = fetchone("SELECT hash_md5 FROM documents WHERE id_document = ?", (id_document,))
    except Exception as exc:
        logging.error("Document généré : relecture impossible", exc_info=exc)
        return _resultat_document_genere(erreur=_ERREUR_NON_RANGE)

    if ligne and ligne['hash_md5'] == empreinte:
        return _resultat_document_genere(id_document, True, chemin_rel, _ERREUR_PAS_CHEZ_LE_BIEN)
    if chemin_ecrit:
        _retirer_fichier_genere(chemin_ecrit)
    return _resultat_document_genere(erreur=_ERREUR_NON_RANGE)

def enregistrer_document_genere(pdf_bytes, nature, id_locataire, periode, nom_fichier) -> dict:
    """Documentation retirée de la version publique."""
    chemin_ecrit = None
    try:
        type_document = NATURES_DOCUMENT_GENERE.get(nature)
        if type_document is None:
            return _resultat_document_genere(erreur=f"nature de document inconnue : {nature!r}")
        if not isinstance(pdf_bytes, bytes) or not pdf_bytes.startswith(b'%PDF'):
            return _resultat_document_genere(erreur="le document remis n'est pas un PDF")
        locataire = fetchone(
            "SELECT id_locataire, id_bien_affecte FROM locataires WHERE id_locataire = ?",
            (id_locataire,))
        if not locataire:
            return _resultat_document_genere(erreur=f"locataire inconnu : {id_locataire!r}")
        lecture = _lire_periode_document(periode)
        if lecture is None:
            return _resultat_document_genere(erreur=_ERREUR_PERIODE)
        annee, periode_lettres = lecture
        id_bien = locataire.get('id_bien_affecte')

        racine = os.path.realpath(UPLOAD_DIR)
        empreinte = hashlib.md5(pdf_bytes).hexdigest()

        existant = fetchone(
            """SELECT id_document, chemin_fichier, type_entite, id_entite, type_document FROM documents
               WHERE hash_md5 = ? AND COALESCE(archive, 0) = 0 ORDER BY id_document LIMIT 1""",
            (empreinte,))
        if existant:
            if (existant['type_entite'], existant['id_entite'], existant['type_document']) == (
                    'locataire', id_locataire, type_document):
                if not _fichier_range_present(
                        racine, existant['id_document'], existant['chemin_fichier'], pdf_bytes):
                    return _resultat_document_genere(erreur=_ERREUR_NON_RANGE)
                return _document_deja_range(existant['id_document'], existant['chemin_fichier'], id_bien)
            return _resultat_document_genere(
                erreur=f"document identique déjà rangé ({existant['id_document']}) : non rangé une seconde fois")

        prefixe = f"docgen-{nature}-{id_locataire}-{periode}-v"
        plus_grand, derniere = _versions_de_la_serie(prefixe)
        if derniere and _meme_document(racine, derniere['chemin_fichier'], pdf_bytes):
            return _document_deja_range(derniere['id_document'], derniere['chemin_fichier'], id_bien)
        numero = plus_grand + 1
        id_document = f"{prefixe}{numero:03d}"
        titre = f"{_TITRES_DOCUMENT_GENERE[nature]} — {periode_lettres}"
        if numero > 1:
            titre += f" — version {numero} du {date.today():%d/%m/%Y}"

        base = os.path.splitext(str(nom_fichier or ''))[0]
        base = re.sub(r'[^A-Za-z0-9._-]', '_', base)[:80] or 'document'
        nom_ecrit = f"{base}-{empreinte[:8]}.pdf"
        chemin_abs = os.path.realpath(os.path.join(racine, 'documents_generes', periode[:4], nom_ecrit))
        if not chemin_abs.startswith(racine + os.sep):
            return _resultat_document_genere(erreur=_ERREUR_NON_RANGE)
        chemin_rel = os.path.relpath(chemin_abs, racine).replace(os.sep, '/')
        issue = _ecrire_fichier_genere(chemin_abs, pdf_bytes)
        if issue is None:
            return _resultat_document_genere(erreur=_ERREUR_NON_RANGE)
        if issue:
            chemin_ecrit = chemin_abs

        try:
            ajouter_document_enrichi(
                id_document=id_document, type_entite='locataire', id_entite=id_locataire,
                type_document=type_document, nom_fichier=nom_ecrit,
                date_emission=date.today().isoformat(), statut='Valide',
                notes=f"Document généré et remis au locataire ({periode}).",
                chemin_fichier=chemin_rel, nom_affiche=titre,
                chemin_fichier_absolu=chemin_abs, hash_md5=empreinte,
                niveau_exploitation='exploite', annee_document=annee,
                biens_lies=[id_bien] if id_bien else None)
        except Exception as exc:
            logging.error("Document généré : ligne ou lien au bien non enregistré", exc_info=exc)
            return _apres_echec_de_la_ligne(id_document, empreinte, chemin_rel, chemin_ecrit)
        return _resultat_document_genere(id_document, True, chemin_rel)
    except Exception as exc:
        logging.error("Document généré : rangement impossible", exc_info=exc)
        if chemin_ecrit:
            _retirer_fichier_genere(chemin_ecrit)
        return _resultat_document_genere(erreur=_ERREUR_NON_RANGE)

def ranger_document_etat_des_lieux(id_edl, empreinte=''):
    """Documentation retirée de la version publique."""
    if get_document_par_hash_md5(empreinte):
        empreinte = ''
    id_document = f'edl-{id_edl}'
    with get_db_context(commit=True) as conn:
        edl = conn.execute(
            "SELECT id_locataire, id_bien, type_edl, date_edl, document_chemin, document_nom_affiche FROM etats_lieux "
            "WHERE id_edl = ? AND COALESCE(document_chemin, '') != ''", (id_edl,)).fetchone()
        if edl is None:
            return None
        annee = edl['date_edl'][:4]
        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, nom_affiche,
                                      date_emission, statut, chemin_fichier, hash_md5, annee_document)
               VALUES (?, 'locataire', ?, ?, ?, ?, ?, 'Valide', ?, ?, ?)""",
            (id_document, edl['id_locataire'],
             'État des lieux sortie' if edl['type_edl'] == 'Sortie' else 'État des lieux entrée',
             edl['document_nom_affiche'], edl['document_nom_affiche'], edl['date_edl'], edl['document_chemin'], empreinte,
             int(annee) if re.fullmatch(r'[0-9]{4}', annee) else None))
        conn.execute("INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?, ?, 'direct')",
                     (id_document, edl['id_bien']))
        conn.execute("INSERT INTO document_locataires (id_document, id_locataire) VALUES (?, ?)",
                     (id_document, edl['id_locataire']))
    return id_document

def lire_copie_facture(id_locataire, periode):
    """Documentation retirée de la version publique."""
    prefixe = f"docgen-facture-{id_locataire}-{periode}-v"
    lignes = fetchall(
        "SELECT id_document, chemin_fichier, hash_md5, date_emission FROM documents WHERE substr(id_document, 1, ?) = ?",
        (len(prefixe), prefixe))
    versions = {}
    for ligne in lignes:
        fin = ligne['id_document'][len(prefixe):]
        if re.fullmatch(r'[0-9]+', fin):
            versions[int(fin)] = ligne
    racine = os.path.realpath(UPLOAD_DIR)
    for numero in sorted(versions):
        ligne = versions[numero]
        chemin = os.path.realpath(os.path.join(racine, ligne['chemin_fichier'] or ''))
        octets = None
        if chemin.startswith(racine + os.sep):
            try:
                with open(chemin, 'rb') as f:
                    octets = f.read()
            except OSError:
                octets = None
        if octets is not None and hashlib.md5(octets).hexdigest() == ligne['hash_md5']:
            return {'id_document': ligne['id_document'], 'octets': octets, 'date': ligne['date_emission']}
        logging.warning("Copie de facture écartée (fichier absent ou modifié) : %s", ligne['id_document'])
    return None

def ajouter_document_locataire(id_locataire, categorie, nom_fichier, chemin_fichier, notes=''):
    """Documentation retirée de la version publique."""
    from datetime import datetime as _dt
    with get_db_context(commit=True) as conn:
        conn.execute(
            """INSERT INTO documents_locataire
                   (id_locataire, categorie, nom_fichier, chemin_fichier, date_ajout, notes)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (id_locataire, categorie, nom_fichier, chemin_fichier,
             _dt.now().strftime('%Y-%m-%d %H:%M:%S'), notes)
        )

def get_documents_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchall(
        """SELECT * FROM documents_locataire
            WHERE id_locataire=? AND archive=0
            ORDER BY categorie, date_ajout DESC""",
        (id_locataire,)
    )

def supprimer_document_locataire(id_document):
    """Documentation retirée de la version publique."""
    from datetime import datetime as _dt
    with get_db_context(commit=True) as conn:
        conn.execute(
            "UPDATE documents_locataire SET archive=1, date_archive=? WHERE id_document=?",
            (_dt.now().strftime('%Y-%m-%d %H:%M:%S'), id_document)
        )

def get_document_locataire_by_id(id_document):
    """Documentation retirée de la version publique."""
    return fetchone("SELECT * FROM documents_locataire WHERE id_document=?", (id_document,))

def ajouter_document_flux(id_transaction, nom_fichier, chemin_fichier, notes=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("""
            INSERT INTO documents_flux (id_transaction, nom_fichier, chemin_fichier, date_ajout, notes)
            VALUES (?, ?, ?, date('now'), ?)
        """, (id_transaction, nom_fichier, chemin_fichier, notes))

def get_documents_flux(id_transaction):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        rows = conn.execute("""
            SELECT * FROM documents_flux
            WHERE id_transaction = ? AND archive = 0
            ORDER BY date_ajout DESC
        """, (id_transaction,)).fetchall()
        return [dict(r) for r in rows]

def supprimer_document_flux(id_document):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("""
            UPDATE documents_flux SET archive = 1, date_archive = date('now')
            WHERE id_document = ?
        """, (id_document,))

CATEGORIE_PHOTO_PRESENTATION = 'Photo de présentation'
EXTENSIONS_PHOTOS_BIEN = ('jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp')
LIBELLE_FORMATS_PHOTOS = 'JPG, PNG, GIF, WebP, BMP'

CATEGORIES_PHOTOS_BIEN = [
    'Général',
    CATEGORIE_PHOTO_PRESENTATION,
    'État des lieux entrée',
    'État des lieux sortie',
    'Travaux — Avant',
    'Travaux — Après',
    'Sinistre',
    'Extérieur',
    'Parties communes',
]

def ajouter_photo_bien(id_bien, nom_fichier, chemin_fichier, legende='', categorie='Général', date_prise=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("""
            INSERT INTO photos_bien (id_bien, nom_fichier, chemin_fichier, legende, categorie, date_prise)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (id_bien, nom_fichier, chemin_fichier, legende, categorie, date_prise))

def get_photos_bien(id_bien, categorie=None):
    """Documentation retirée de la version publique."""
    if categorie:
        return fetchall("""
            SELECT * FROM photos_bien
            WHERE id_bien = ? AND categorie = ? AND archive = 0
            ORDER BY date_prise DESC, date_ajout DESC
        """, (id_bien, categorie))
    return fetchall("""
        SELECT * FROM photos_bien
        WHERE id_bien = ? AND archive = 0
        ORDER BY date_prise DESC, date_ajout DESC
    """, (id_bien,))

def get_photo_bien(id_photo):
    return fetchone("SELECT * FROM photos_bien WHERE id_photo = ?", (id_photo,))

def supprimer_photo_bien(id_photo):
    """Documentation retirée de la version publique."""
    execute("""
        UPDATE photos_bien SET archive = 1, date_archive = date('now')
        WHERE id_photo = ?
    """, (id_photo,))

def modifier_photo_bien(id_photo, legende, categorie, date_prise):
    """Documentation retirée de la version publique."""
    execute("""
        UPDATE photos_bien SET legende = ?, categorie = ?, date_prise = ?
        WHERE id_photo = ?
    """, (legende, categorie, date_prise, id_photo))

def compter_photos_bien(id_bien):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        r = conn.execute(
            "SELECT COUNT(*) FROM photos_bien WHERE id_bien = ? AND archive = 0",
            (id_bien,)
        ).fetchone()
        return r[0]

def _normaliser_type_document(texte):
    """Documentation retirée de la version publique."""
    if texte is None:
        return ''
    s = str(texte).strip().lower()
    if not s:
        return ''
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))

    s = re.sub(r"[.,;:'\"`/\\\-_()\[\]{}—–]", ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

TYPES_PROTEGES_ARCHIVAGE = {

    'Contrat de bail', 'Bail garage / parking', 'Avenant au bail',

    'État des lieux entrée', 'État des lieux sortie',

    'Contrat de syndic', 'Mandat de gestion',

    'Attestation de régularité fiscale',
    'Déclaration fiscale annuelle (2044/2031/2065)',

    'K-bis (extrait RCS)', 'Statuts signés (version en vigueur)',

    'Acte juridique', 'Reglement de copropriete',

    'DPE (Diagnostic de Performance Énergétique)',
    'Diagnostic amiante (DTA — avant 1997)',
    'Diagnostic plomb (CREP — avant 1949)',
    'Diagnostic électricité (installation > 15 ans)',
    'Diagnostic gaz (installation > 15 ans)',
    'État des risques et pollutions (ERP)',
    'Mesurage loi Boutin (surface habitable)',
    'Diagnostic termites',
    'Assainissement non collectif (SPANC)',
}

SEUIL_ARCHIVAGE_ANNEE = 2024

def get_candidats_archivage(annee_max=None, type_document=None,
                            id_societe=None, id_bien=None,
                            limit=None, offset=0):
    """Documentation retirée de la version publique."""
    if annee_max is None:
        annee_max = SEUIL_ARCHIVAGE_ANNEE

    proteges_norm = sorted({_normaliser_type_document(t) for t in TYPES_PROTEGES_ARCHIVAGE})
    placeholders_proteges = ','.join('?' * len(proteges_norm))

    conditions = [
        "d.archive = 0",
        "d.annee_document IS NOT NULL",
        f"d.annee_document < ?",

        "d.type_document IS NOT NULL",
        f"_norm_type_doc_archivage(d.type_document) NOT IN ({placeholders_proteges})",
    ]
    params = [annee_max] + proteges_norm

    if type_document:
        conditions.append("d.type_document = ?")
        params.append(type_document)

    if id_bien:
        conditions.append(
            "EXISTS (SELECT 1 FROM document_biens db2 WHERE db2.id_document = d.id_document AND db2.id_bien = ?)"
        )
        params.append(id_bien)
    elif id_societe:
        conditions.append(
            "EXISTS (SELECT 1 FROM document_biens db2 JOIN biens b ON b.id_bien = db2.id_bien "
            "WHERE db2.id_document = d.id_document AND b.id_societe = ?)"
        )
        params.append(id_societe)

    where = " AND ".join(conditions)

    sql = f"""
        SELECT d.id_document, d.type_entite, d.id_entite, d.type_document,
               d.nom_fichier, d.nom_affiche, d.annee_document, d.date_emission,
               d.statut, d.archive, d.date_archive,
               COALESCE(
                   (SELECT b.adresse_complete
                    FROM document_biens db2 JOIN biens b ON b.id_bien = db2.id_bien
                    WHERE db2.id_document = d.id_document LIMIT 1),
                   d.id_entite
               ) AS libelle_bien,
               (SELECT s.nom_societe FROM document_biens db2
                JOIN biens b ON b.id_bien = db2.id_bien
                JOIN societes s ON s.id_societe = b.id_societe
                WHERE db2.id_document = d.id_document LIMIT 1) AS nom_societe
          FROM documents d
         WHERE {where}
         ORDER BY d.annee_document ASC, d.type_document, d.id_document
    """
    if limit is not None:
        sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"

    with get_db_context() as conn:

        conn.create_function(
            '_norm_type_doc_archivage', 1, _normaliser_type_document,
            deterministic=True,
        )
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(r) for r in rows]

def count_candidats_archivage(annee_max=None, type_document=None,
                              id_societe=None, id_bien=None):
    """Documentation retirée de la version publique."""
    if annee_max is None:
        annee_max = SEUIL_ARCHIVAGE_ANNEE

    proteges_norm = sorted({_normaliser_type_document(t) for t in TYPES_PROTEGES_ARCHIVAGE})
    placeholders_proteges = ','.join('?' * len(proteges_norm))

    conditions = [
        "d.archive = 0",
        "d.annee_document IS NOT NULL",
        f"d.annee_document < ?",

        "d.type_document IS NOT NULL",
        f"_norm_type_doc_archivage(d.type_document) NOT IN ({placeholders_proteges})",
    ]
    params = [annee_max] + proteges_norm

    if type_document:
        conditions.append("d.type_document = ?")
        params.append(type_document)

    if id_bien:
        conditions.append(
            "EXISTS (SELECT 1 FROM document_biens db2 WHERE db2.id_document = d.id_document AND db2.id_bien = ?)"
        )
        params.append(id_bien)
    elif id_societe:
        conditions.append(
            "EXISTS (SELECT 1 FROM document_biens db2 JOIN biens b ON b.id_bien = db2.id_bien "
            "WHERE db2.id_document = d.id_document AND b.id_societe = ?)"
        )
        params.append(id_societe)

    where = " AND ".join(conditions)
    sql = f"SELECT COUNT(*) AS total FROM documents d WHERE {where}"
    with get_db_context() as conn:

        conn.create_function(
            '_norm_type_doc_archivage', 1, _normaliser_type_document,
            deterministic=True,
        )
        row = conn.execute(sql, tuple(params)).fetchone()
    return row['total'] if row else 0

def get_documents_sans_date(limit=None, offset=0):
    """Documentation retirée de la version publique."""
    sql = """
        SELECT d.id_document, d.type_entite, d.id_entite, d.type_document,
               d.nom_fichier, d.nom_affiche, d.annee_document, d.date_emission,
               d.statut, d.archive, d.date_archive,
               COALESCE(
                   (SELECT b.adresse_complete
                    FROM document_biens db2 JOIN biens b ON b.id_bien = db2.id_bien
                    WHERE db2.id_document = d.id_document LIMIT 1),
                   d.id_entite
               ) AS libelle_bien,
               (SELECT s.nom_societe FROM document_biens db2
                JOIN biens b ON b.id_bien = db2.id_bien
                JOIN societes s ON s.id_societe = b.id_societe
                WHERE db2.id_document = d.id_document LIMIT 1) AS nom_societe
          FROM documents d
         WHERE d.archive = 0
           AND (d.annee_document IS NULL OR d.annee_document = '')
         ORDER BY d.type_document, d.id_document
    """
    if limit is not None:
        sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"
    return fetchall(sql)

def count_documents_sans_date():
    """Documentation retirée de la version publique."""
    row = fetchone(
        "SELECT COUNT(*) AS total FROM documents WHERE archive = 0 AND (annee_document IS NULL OR annee_document = '')"
    )
    return row['total'] if row else 0

def archiver_document(id_document: str, date_archive: str = None) -> bool:
    """Documentation retirée de la version publique."""
    if date_archive is None:
        date_archive = datetime.now().strftime('%Y-%m-%d')
    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            "UPDATE documents SET archive = 1, date_archive = ? WHERE id_document = ? AND archive = 0",
            (date_archive, id_document)
        )
        return cur.rowcount > 0

def desarchiver_document(id_document: str) -> bool:
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            "UPDATE documents SET archive = 0, date_archive = NULL WHERE id_document = ? AND archive = 1",
            (id_document,)
        )
        return cur.rowcount > 0

def archiver_documents_multiples(ids: list) -> int:
    """Documentation retirée de la version publique."""
    if not ids:
        return 0
    date_archive = datetime.now().strftime('%Y-%m-%d')
    total = 0
    with get_db_context(commit=True) as conn:
        for id_doc in ids:
            cur = conn.execute(
                "UPDATE documents SET archive = 1, date_archive = ? WHERE id_document = ? AND archive = 0",
                (date_archive, id_doc)
            )
            total += cur.rowcount
    return total

def definir_annee_document(id_document: str, annee: int) -> bool:
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            "UPDATE documents SET annee_document = ? WHERE id_document = ?",
            (int(annee), id_document)
        )
        return cur.rowcount > 0

def get_documents_par_syndic(id_syndic: str, inclure_archives: bool = False) -> list:
    """Documentation retirée de la version publique."""
    clause_statut = "" if inclure_archives else " AND (d.statut IS NULL OR d.statut != 'Archive')"
    return fetchall(
        f"""SELECT d.*
              FROM documents d
             WHERE d.type_entite = 'syndic'
               AND d.id_entite = ?
               AND (d.archive = 0 OR d.archive IS NULL)
               {clause_statut}
             ORDER BY d.date_emission DESC, d.id_document""",
        (id_syndic,)
    )

def get_documents_par_gestionnaire(id_gestionnaire: str, inclure_archives: bool = False) -> list:
    """Documentation retirée de la version publique."""
    clause_statut = "" if inclure_archives else " AND (d.statut IS NULL OR d.statut != 'Archive')"
    return fetchall(
        f"""SELECT d.*
              FROM documents d
             WHERE d.type_entite = 'gestionnaire'
               AND d.id_entite = ?
               AND (d.archive = 0 OR d.archive IS NULL)
               {clause_statut}
             ORDER BY d.date_emission DESC, d.id_document""",
        (id_gestionnaire,)
    )

MODELES_COURRIER_DEFAUT = [
    {
        'nom': 'Relance amiable (1er rappel)',
        'type_courrier': 'Email',
        'categorie': 'Relance',
        'objet_template': 'Rappel \u2014 Loyer impay\u00e9 \u2014 {adresse}',
        'contenu_template': (
            'Madame, Monsieur {locataire},\n\n'
            'Sauf erreur de notre part, nous constatons un solde impay\u00e9 de {montant_total}\u00a0\u20ac'
            ' pour le bien situ\u00e9 au {adresse}.\n\n'
            '{detail_impayes}\n\n'
            'Nous vous remercions de bien vouloir r\u00e9gulariser cette situation dans les meilleurs d\u00e9lais.\n\n'
            'Cordialement,\n{bailleur}'
        ),
        'base_legale': '',
    },
    {
        'nom': 'Mise en demeure (3\u00e8me relance)',
        'type_courrier': 'Lettre RAR',
        'categorie': 'Relance',
        'objet_template': 'MISE EN DEMEURE \u2014 Loyer impay\u00e9 \u2014 {adresse}',
        'contenu_template': (
            'Madame, Monsieur {locataire},\n\n'
            'Par la pr\u00e9sente, nous vous mettons en demeure de r\u00e9gler la somme de {montant_total}\u00a0\u20ac'
            ' correspondant aux loyers et charges impay\u00e9s pour le logement situ\u00e9 au {adresse}.\n\n'
            '{detail_impayes}\n\n'
            'La pr\u00e9sente vaut mise en demeure au sens de l\'article\u00a01344 du Code Civil. '
            '\u00c0 d\u00e9faut de r\u00e9gularisation dans un d\u00e9lai de huit\u00a0(8) jours \u00e0 compter de la r\u00e9ception'
            ' de la pr\u00e9sente, nous nous r\u00e9serverons le droit de faire d\u00e9livrer un commandement de payer'
            ' par commissaire de justice, conform\u00e9ment \u00e0 l\'article\u00a024 de la loi n\u00b089-462'
            ' du 6\u00a0juillet\u00a01989.\n\n'
            'Nous vous prions d\'agr\u00e9er, Madame, Monsieur, nos salutations distingu\u00e9es.\n\n'
            '{bailleur}'
        ),
        'base_legale': 'Art. 24 loi 89-462, Art. 1344 Code Civil',
    },
    {
        'nom': 'Demande attestation assurance MRH',
        'type_courrier': 'Email',
        'categorie': 'Information',
        'objet_template': 'Demande d\'attestation d\'assurance \u2014 {adresse}',
        'contenu_template': (
            'Madame, Monsieur {locataire},\n\n'
            'Conform\u00e9ment \u00e0 l\'article\u00a07g de la loi n\u00b089-462 du 6\u00a0juillet\u00a01989, nous vous rappelons'
            ' que vous \u00eates tenu(e) de justifier annuellement de la souscription d\'une assurance habitation'
            ' couvrant les risques locatifs.\n\n'
            'Nous vous prions de bien vouloir nous transmettre votre attestation d\'assurance en cours de validit\u00e9'
            ' pour le logement situ\u00e9 au {adresse}.\n\n'
            'Cordialement,\n{bailleur}'
        ),
        'base_legale': 'Art. 7g loi 89-462',
    },
    {
        'nom': 'Notification r\u00e9vision de loyer (IRL)',
        'type_courrier': 'Lettre simple',
        'categorie': 'Information',
        'objet_template': 'R\u00e9vision annuelle de votre loyer \u2014 {adresse}',
        'contenu_template': (
            'Madame, Monsieur {locataire},\n\n'
            'Conform\u00e9ment \u00e0 l\'article\u00a017-1 de la loi n\u00b089-462 du 6\u00a0juillet\u00a01989 et aux dispositions'
            ' de votre bail, nous avons l\'honneur de vous notifier la r\u00e9vision annuelle de votre loyer.\n\n'
            'Logement\u00a0: {adresse}\n'
            'Loyer actuel\u00a0: {loyer_actuel}\u00a0\u20ac/mois\n'
            'Nouveau loyer r\u00e9vis\u00e9\u00a0: {nouveau_loyer}\u00a0\u20ac/mois\n'
            'Indice de r\u00e9f\u00e9rence\u00a0: {indice_ref} (valeur\u00a0: {valeur_irl})\n'
            'Variation\u00a0: {variation_pct}\u00a0%\n\n'
            'Cette r\u00e9vision prend effet \u00e0 compter du {date_effet}.\n\n'
            'Cordialement,\n{bailleur}'
        ),
        'base_legale': 'Art. 17-1 loi 89-462',
    },
    {
        'nom': 'Avis de r\u00e9gularisation de charges',
        'type_courrier': 'Lettre simple',
        'categorie': 'R\u00e9gularisation',
        'objet_template': 'R\u00e9gularisation des charges {annee} \u2014 {adresse}',
        'contenu_template': (
            'Madame, Monsieur {locataire},\n\n'
            'Conform\u00e9ment \u00e0 l\'article\u00a023 de la loi n\u00b089-462, nous proc\u00e9dons \u00e0 la r\u00e9gularisation'
            ' annuelle des charges pour l\'ann\u00e9e {annee}.\n\n'
            'Provisions appel\u00e9es\u00a0: {charges_appelees}\u00a0\u20ac\n'
            'Charges r\u00e9elles\u00a0: {charges_reelles}\u00a0\u20ac\n'
            'Solde\u00a0: {ecart}\u00a0\u20ac\n\n'
            '{texte_ecart}\n\n'
            'Les justificatifs sont \u00e0 votre disposition pendant six mois \u00e0 compter de l\'envoi'
            ' du d\u00e9compte.\n\n'
            'Cordialement,\n{bailleur}'
        ),
        'base_legale': 'Art. 23 loi 89-462',
    },
]

def get_modeles_courrier(categorie=None):
    """Documentation retirée de la version publique."""
    if categorie:
        rows = fetchall(
            "SELECT * FROM modeles_courrier WHERE actif=1 AND categorie=? ORDER BY nom",
            (categorie,)
        )
    else:
        rows = fetchall(
            "SELECT * FROM modeles_courrier WHERE actif=1 ORDER BY categorie, nom"
        )
    return [dict(r) for r in rows]

def get_modele_courrier(id_modele):
    """Documentation retirée de la version publique."""
    row = fetchone(
        "SELECT * FROM modeles_courrier WHERE id_modele=?", (id_modele,)
    )
    return dict(row) if row else None

def remplir_modele(id_modele, variables):
    """Documentation retirée de la version publique."""
    modele = get_modele_courrier(id_modele)
    if not modele:
        return None
    objet   = modele['objet_template']
    contenu = modele['contenu_template']
    for cle, valeur in (variables or {}).items():
        placeholder = '{' + cle + '}'
        objet   = objet.replace(placeholder, str(valeur) if valeur is not None else '')
        contenu = contenu.replace(placeholder, str(valeur) if valeur is not None else '')
    return {'objet': objet, 'contenu': contenu}

def initialiser_modeles_courrier_defaut():
    """Documentation retirée de la version publique."""
    import uuid as _uuid
    for m in MODELES_COURRIER_DEFAUT:
        existing = fetchone(
            "SELECT id_modele FROM modeles_courrier WHERE nom=?", (m['nom'],)
        )
        if existing:
            continue
        id_modele = 'MOD-' + _uuid.uuid4().hex[:8].upper()
        execute(
            """INSERT INTO modeles_courrier
               (id_modele, nom, type_courrier, categorie,
                objet_template, contenu_template, base_legale, actif)
               VALUES (?,?,?,?,?,?,?,1)""",
            (id_modele,
             m['nom'],
             m['type_courrier'],
             m['categorie'],
             m['objet_template'],
             m['contenu_template'],
             m.get('base_legale', ''))
        )

MODELES_EMAIL_DEFAUT = [
    {
        'id_modele': 'quittance',
        'nom': 'Envoi de quittance',
        'sujet': 'Quittance de loyer {{ mois_facturation }} — {{ adresse_complete }}',
        'corps': (
            "Madame, Monsieur {{ identite_complete }},\n\n"
            "Veuillez trouver ci-dessous votre quittance de loyer pour la période {{ mois_facturation }}.\n\n"
            "Bien : {{ adresse_complete }}\n"
            "Loyer HC : {{ loyer_hc_appele }} €\n"
            "Charges  : {{ charges_appelees }} €\n"
            "Total    : {{ total_appele }} €\n\n"
            "Vous pouvez consulter et imprimer votre quittance en cliquant sur le lien suivant :\n"
            "{{ url_quittance }}\n\n"
            "Cordialement,\n"
            "{{ representant_legal }}\n"
            "{{ nom_societe }}"
        ),
        'variables': 'identite_complete, mois_facturation, adresse_complete, loyer_hc_appele, charges_appelees, total_appele, url_quittance, representant_legal, nom_societe',
        'categorie': 'quittance',
    },
    {
        'id_modele': 'relance_niveau1',
        'nom': 'Relance amiable (niveau 1)',
        'sujet': 'Rappel de paiement — {{ mois_facturation }}',
        'corps': (
            "Madame, Monsieur {{ identite_complete }},\n\n"
            "Sauf erreur de notre part, nous n'avons pas encore reçu le règlement de votre loyer "
            "pour le mois de {{ mois_facturation }}.\n\n"
            "Montant dû : {{ montant_du }} €\n"
            "Bien : {{ adresse_complete }}\n\n"
            "Nous vous remercions de bien vouloir procéder au règlement dans les meilleurs délais.\n\n"
            "Si votre paiement a été effectué entre-temps, veuillez ne pas tenir compte de ce message.\n\n"
            "Cordialement,\n"
            "{{ representant_legal }}\n"
            "{{ nom_societe }}"
        ),
        'variables': 'identite_complete, mois_facturation, montant_du, adresse_complete, representant_legal, nom_societe',
        'categorie': 'relance',
    },
    {
        'id_modele': 'relance_niveau2',
        'nom': 'Mise en demeure (niveau 2)',
        'sujet': 'MISE EN DEMEURE — Loyer impayé {{ mois_facturation }}',
        'corps': (
            "Madame, Monsieur {{ identite_complete }},\n\n"
            "Malgré notre précédent rappel, nous constatons que le loyer du mois de {{ mois_facturation }} reste impayé.\n\n"
            "Montant dû : {{ montant_du }} €\n"
            "Bien : {{ adresse_complete }}\n\n"
            "Conformément aux dispositions de votre bail, nous vous mettons en demeure de procéder "
            "au règlement de cette somme sous huitaine.\n\n"
            "À défaut de régularisation dans ce délai, nous nous verrons contraints d'engager "
            "les procédures de recouvrement prévues par la loi.\n\n"
            "{{ representant_legal }}\n"
            "{{ nom_societe }}"
        ),
        'variables': 'identite_complete, mois_facturation, montant_du, adresse_complete, representant_legal, nom_societe',
        'categorie': 'relance',
    },
    {
        'id_modele': 'relance_niveau3',
        'nom': 'Mise en demeure — dernier avis avant commandement (niveau 3)',
        'sujet': 'MISE EN DEMEURE — dernier avis — {{ adresse_complete }}',

        'corps': (
            "Madame, Monsieur {{ identite_complete }},\n\n"
            "Sauf erreur de notre part, la somme ci-dessous reste impayée.\n\n"
            "Montant total dû : {{ montant_du }} €\n"
            "Bien : {{ adresse_complete }}\n\n"
            "Nous vous mettons en demeure de régler cette somme sous huit jours.\n\n"
            "{{ phrase_commandement }}\n\n"
            "{% if phrase_fsl %}{{ phrase_fsl }}\n\n{% endif %}"
            "{{ representant_legal }}\n"
            "{{ nom_societe }}"
        ),
        'variables': 'identite_complete, mois_facturation, montant_du, adresse_complete, phrase_commandement, phrase_fsl, representant_legal, nom_societe',
        'categorie': 'relance',
    },
    {
        'id_modele': 'alerte_bail',
        'nom': 'Alerte expiration bail',
        'sujet': 'Votre bail arrive à échéance — {{ adresse_complete }}',
        'corps': (
            "Madame, Monsieur {{ identite_complete }},\n\n"
            "Nous vous informons que votre bail pour le bien situé {{ adresse_complete }} "
            "arrive à échéance le {{ date_expiration_bail }}.\n\n"
            "{{ message_renouvellement }}\n\n"
            "N'hésitez pas à nous contacter pour toute question.\n\n"
            "Cordialement,\n"
            "{{ representant_legal }}\n"
            "{{ nom_societe }}"
        ),
        'variables': 'identite_complete, adresse_complete, date_expiration_bail, message_renouvellement, representant_legal, nom_societe',
        'categorie': 'bail',
    },
    {
        'id_modele': 'demande_assurance',
        'nom': "Demande d'attestation d'assurance",
        'sujet': "Attestation d'assurance habitation — {{ adresse_complete }}",
        'corps': (
            "Madame, Monsieur {{ identite_complete }},\n\n"
            "Conformément à l'article 7g de la loi n° 89-462 du 6 juillet 1989, "
            "le locataire est tenu de justifier d'une assurance habitation couvrant les risques locatifs.\n\n"
            "{% if assurance_date_fin %}"
            "Votre attestation actuelle arrive à échéance le {{ assurance_date_fin }}."
            "{% else %}"
            "Nous n'avons pas reçu d'attestation d'assurance pour votre logement situé {{ adresse_complete }}."
            "{% endif %}\n\n"
            "Nous vous remercions de bien vouloir nous transmettre votre nouvelle attestation "
            "dans les meilleurs délais.\n\n"
            "Cordialement,\n"
            "{{ representant_legal }}\n"
            "{{ nom_societe }}"
        ),
        'variables': 'identite_complete, adresse_complete, assurance_date_fin, representant_legal, nom_societe',
        'categorie': 'assurance',
    },
    {
        'id_modele': 'avis_echeance',
        'nom': "Avis d'échéance mensuel",
        'sujet': "Avis d'échéance {{ mois_label }} — {{ adresse }}",

        'corps': (
            "Bonjour {{ civilite }} {{ nom }},\n\n"
            "Veuillez trouver ci-joint l'avis d'échéance pour le mois de {{ mois_label }}\n"
            "concernant le logement situé {{ adresse }}.\n\n"
            "Montant du loyer hors charges : {{ loyer_hc }} €\n"
            "Provision pour charges : {{ charges }} €\n"
            "{% if report_type == 'arriere' %}Arriéré ajouté : +{{ report }} €\n{% endif %}"
            "{% if report_type == 'credit' %}Trop-perçu déduit : -{{ report }} €\n{% endif %}"
            "{% if deja_regle and deja_regle != '0.00' %}Déjà réglé : -{{ deja_regle }} €\n{% endif %}"
            "Total à régler : {{ total }} €\n\n"
            "Date limite de paiement : {{ date_limite }}\n\n"
            "Nous vous remercions de procéder au règlement dans les délais impartis.\n\n"
            "Cordialement,\n"
            "{{ nom_societe }}"
        ),
        'variables': 'civilite, nom, mois_label, adresse, loyer_hc, charges, report, report_type, report_libelle, deja_regle, total, date_limite, nom_societe',
        'categorie': 'avis',
    },
]

_CORPS_AVIS_ECHEANCE_V1 = (
    "Bonjour {{ civilite }} {{ nom }},\n\n"
    "Veuillez trouver ci-joint l'avis d'échéance pour le mois de {{ mois_label }}\n"
    "concernant le logement situé {{ adresse }}.\n\n"
    "Montant du loyer hors charges : {{ loyer_hc }} €\n"
    "Provision pour charges : {{ charges }} €\n"
    "Total à régler : {{ total }} €\n\n"
    "Date limite de paiement : {{ date_limite }}\n\n"
    "Nous vous remercions de procéder au règlement dans les délais impartis.\n\n"
    "Cordialement,\n"
    "{{ nom_societe }}"
)

_NOM_RELANCE_NIVEAU3_V1 = 'Commandement de payer (niveau 3)'
_SUJET_RELANCE_NIVEAU3_V1 = 'COMMANDEMENT DE PAYER — {{ adresse_complete }}'
_CORPS_RELANCE_NIVEAU3_V1 = (
    "Madame, Monsieur {{ identite_complete }},\n\n"
    "Le présent courrier fait suite à notre mise en demeure restée sans effet.\n\n"
    "Montant total dû : {{ montant_du }} €\n"
    "Bien : {{ adresse_complete }}\n\n"
    "Conformément à l'article 24 de la loi n° 89-462 du 6 juillet 1989, "
    "nous vous signifions le présent commandement de payer.\n\n"
    "Vous disposez d'un délai de DEUX MOIS pour régulariser votre situation. "
    "Passé ce délai, la clause résolutoire du bail pourra être mise en œuvre.\n\n"
    "Nous vous rappelons que vous pouvez saisir le Fonds de Solidarité pour le Logement (FSL) "
    "de votre département pour obtenir une aide.\n\n"
    "{{ representant_legal }}\n"
    "{{ nom_societe }}"
)

def initialiser_modeles_email_defaut():
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        for m in MODELES_EMAIL_DEFAUT:
            exists = conn.execute(
                "SELECT 1 FROM modeles_email WHERE id_modele = ?", (m['id_modele'],)
            ).fetchone()
            if not exists:
                conn.execute("""
                    INSERT INTO modeles_email (id_modele, nom, sujet, corps, variables, categorie)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (m['id_modele'], m['nom'], m['sujet'], m['corps'],
                      m['variables'], m['categorie']))

        _avis_defaut = next(
            m for m in MODELES_EMAIL_DEFAUT if m['id_modele'] == 'avis_echeance')
        conn.execute(
            "UPDATE modeles_email SET corps = ?, variables = ? "
            "WHERE id_modele = 'avis_echeance' AND corps = ?",
            (_avis_defaut['corps'], _avis_defaut['variables'],
             _CORPS_AVIS_ECHEANCE_V1))

        _n3 = next(m for m in MODELES_EMAIL_DEFAUT if m['id_modele'] == 'relance_niveau3')
        conn.execute(
            "UPDATE modeles_email SET "
            "nom = CASE WHEN nom = ? THEN ? ELSE nom END, "
            "sujet = CASE WHEN sujet = ? THEN ? ELSE sujet END, "
            "corps = ?, variables = ? "
            "WHERE id_modele = 'relance_niveau3' AND REPLACE(corps, char(13), '') = ?",
            (_NOM_RELANCE_NIVEAU3_V1, _n3['nom'], _SUJET_RELANCE_NIVEAU3_V1, _n3['sujet'],
             _n3['corps'], _n3['variables'], _CORPS_RELANCE_NIVEAU3_V1))

def get_modeles_email(categorie=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        if categorie:
            rows = conn.execute(
                "SELECT * FROM modeles_email WHERE categorie = ? ORDER BY nom",
                (categorie,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM modeles_email ORDER BY categorie, nom"
            ).fetchall()
    return [dict(r) for r in rows]

def get_modele_email(id_modele):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        row = conn.execute(
            "SELECT * FROM modeles_email WHERE id_modele = ?", (id_modele,)
        ).fetchone()
    return dict(row) if row else None

def sauvegarder_modele_email(id_modele, nom, sujet, corps, variables='', categorie='general'):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO modeles_email (id_modele, nom, sujet, corps, variables, categorie)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (id_modele, nom, sujet, corps, variables, categorie))

def analyser_modele_email(sujet, corps, variables_connues=None):
    """Documentation retirée de la version publique."""
    from jinja2 import BaseLoader, TemplateSyntaxError, meta, nodes
    from jinja2.sandbox import SandboxedEnvironment

    env = SandboxedEnvironment(loader=BaseLoader())
    problemes = []
    for partie, texte in (('sujet', sujet or ''), ('corps', corps or '')):
        try:
            arbre = env.parse(texte)

            inconnues = meta.find_undeclared_variables(arbre) - set(env.globals) - set(variables_connues or ())
        except TemplateSyntaxError as erreur:
            problemes.append({'nature': 'syntaxe', 'partie': partie, 'ligne': erreur.lineno, 'variable': None})
            continue
        if variables_connues is None:
            continue
        vues = set()
        for noeud in arbre.find_all(nodes.Name):
            if noeud.name in inconnues and noeud.ctx == 'load' and noeud.name not in vues:
                vues.add(noeud.name)
                problemes.append({'nature': 'variable', 'partie': partie, 'ligne': noeud.lineno,
                                  'variable': noeud.name})
    return problemes

def variables_du_modele(modele):
    """Documentation retirée de la version publique."""
    return {v.strip() for v in (modele.get('variables') or '').split(',') if v.strip()}

def decrire_problemes_modele(problemes):
    """Documentation retirée de la version publique."""
    morceaux = []
    for p in problemes:
        lieu = f"ligne {p['ligne']} du {p['partie']}" if p.get('ligne') else f"{p['partie']}"
        if p['nature'] == 'variable':
            morceaux.append(f"{lieu}, variable « {p['variable']} » inconnue")
        elif p['nature'] == 'syntaxe':
            morceaux.append(f"{lieu}, syntaxe incorrecte")
        else:
            morceaux.append(f"{lieu}, rendu impossible")
    return ' ; '.join(morceaux)

def _rendre_textes(sujet, corps, contexte, variables_connues):
    """Documentation retirée de la version publique."""
    from jinja2 import BaseLoader
    from jinja2.sandbox import SandboxedEnvironment
    problemes = analyser_modele_email(sujet, corps, variables_connues)
    if not problemes:
        env = SandboxedEnvironment(loader=BaseLoader())
        try:
            return env.from_string(sujet).render(**contexte), env.from_string(corps).render(**contexte), []
        except Exception:
            problemes = [{'nature': 'rendu', 'partie': 'corps', 'ligne': None, 'variable': None}]
    return '', '', problemes

def rendre_template_email(id_modele, contexte: dict) -> dict:
    """Documentation retirée de la version publique."""
    modele = get_modele_email(id_modele)
    if not modele:
        return None
    sujet, corps, problemes = _rendre_textes(modele['sujet'], modele['corps'], contexte, set(contexte))
    return {
        'sujet': sujet, 'corps': corps,
        'erreur': decrire_problemes_modele(problemes),
        'variables_inconnues': sorted({p['variable'] for p in problemes if p['nature'] == 'variable'}),
        'id_modele': id_modele, 'nom': modele['nom'],
    }

def rendre_apercu_email(sujet, corps, contexte):
    """Documentation retirée de la version publique."""
    sujet_rendu, corps_rendu, problemes = _rendre_textes(sujet, corps, contexte, None)
    return {'sujet': sujet_rendu, 'corps': corps_rendu, 'erreur': decrire_problemes_modele(problemes)}

def phrase_refus_enregistrement_modele(erreur):
    """Documentation retirée de la version publique."""
    return f"Ce modèle contient une erreur ({erreur}) : corrigez-le, puis enregistrez. Rien n'a été enregistré."

def phrase_refus_envoi_modele(rendu, avec_lien=False):
    """Documentation retirée de la version publique."""
    if not avec_lien:
        return (f"Rien n'a été envoyé : le modèle « {rendu['nom']} » contient une erreur ({rendu['erreur']}). "
                "Corrigez-le dans Paramètres › Modèles d'email.")
    from markupsafe import Markup
    try:
        from flask import url_for
        lien = url_for('parametres.modeles_email_modifier', id_modele=rendu['id_modele'])
    except Exception:
        lien = f"/parametres/emails/{rendu['id_modele']}"
    return Markup("Rien n'a été envoyé : le modèle « {nom} » contient une erreur ({erreur}). Corrigez-le dans "
                  '<a href="{lien}" class="alert-link">Paramètres › Modèles d\'email</a>.').format(
        nom=rendu['nom'], erreur=rendu['erreur'], lien=lien)
