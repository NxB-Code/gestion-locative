# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import os
import uuid
import sqlite3
from datetime import date

from db.core import get_db_context
from services.refus_metier import RefusMetier, message_pour_utilisateur

TYPES_OPERATION = ('depense', 'ligne_bancaire')
TYPE_DOCUMENT = 'Pièce justificative'
RACINE_PIECES = 'pieces'

_ORIGINES = {
    'propre': '',
    'depense': 'de la dépense',
    'loyer': 'du loyer',
    'ligne_bancaire': 'de la ligne bancaire',
}

_FILTRE_ACTIF = ("COALESCE(d.archive, 0) = 0 "
                 "AND COALESCE(d.statut, '') NOT IN ('Archivé', 'Archive')")

class OperationIntrouvable(LookupError):
    """Documentation retirée de la version publique."""

class DepotRefuse(RefusMetier):
    """Documentation retirée de la version publique."""

def _operation(conn, type_entite, id_entite):
    """Documentation retirée de la version publique."""
    if type_entite == 'depense':
        return conn.execute(
            "SELECT id_depense AS ident, date_depense AS jour FROM depenses WHERE id_depense = ?",
            (id_entite,)).fetchone()
    if type_entite == 'ligne_bancaire':
        return conn.execute(
            "SELECT id_ligne AS ident, date_operation AS jour FROM releve_bancaire WHERE id_ligne = ?",
            (id_entite,)).fetchone()
    return None

def _annee(jour):
    jour = (jour or '').strip()
    if len(jour) >= 4 and jour[:4].isdigit():
        return jour[:4]
    return str(date.today().year)

def _propres(conn, type_entite, id_entite, origine='propre'):
    rows = conn.execute(
        f"""SELECT d.id_document, d.nom_affiche, d.nom_fichier
              FROM documents d
             WHERE d.type_entite = ? AND d.id_entite = ? AND d.type_document = ?
               AND {_FILTRE_ACTIF}
             ORDER BY d.date_indexation, d.id_document""",
        (type_entite, id_entite, TYPE_DOCUMENT)).fetchall()
    return [dict(id_document=r['id_document'],
                 nom=r['nom_affiche'] or r['nom_fichier'] or r['id_document'],
                 famille='documents', origine=_ORIGINES[origine],
                 retirable=(origine == 'propre'))
            for r in rows]

def pieces_propres(conn, type_entite, id_entite):
    """Documentation retirée de la version publique."""
    return _propres(conn, type_entite, id_entite)

def reporter_pieces(conn, ancienne_depense, nouvelle_depense):
    """Documentation retirée de la version publique."""
    for piece in _propres(conn, 'depense', ancienne_depense):
        conn.execute("UPDATE documents SET id_entite = ? WHERE id_document = ?", (nouvelle_depense, piece['id_document']))

def pieces_visibles(type_entite, id_entite, conn=None):
    """Documentation retirée de la version publique."""
    if type_entite not in TYPES_OPERATION or not id_entite:
        return []
    if conn is None:
        with get_db_context() as c:
            return pieces_visibles(type_entite, id_entite, conn=c)
    pieces = _propres(conn, type_entite, id_entite)
    if type_entite == 'ligne_bancaire':
        ligne = conn.execute(
            "SELECT id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?",
            (id_entite,)).fetchone()
        matched = (ligne['id_transaction_matched'] or '') if ligne else ''
        depenses = {r['id_depense'] for r in conn.execute(
            "SELECT id_depense FROM depenses WHERE id_ligne_bancaire = ?", (id_entite,))}
        if matched:
            depenses |= {r['id_depense'] for r in conn.execute(
                "SELECT id_depense FROM depenses WHERE id_depense = ?", (matched,))}
        for id_dep in sorted(depenses):
            pieces += _propres(conn, 'depense', id_dep, origine='depense')
        if matched:
            for r in conn.execute(
                    "SELECT id_document, nom_fichier FROM documents_flux "
                    "WHERE id_transaction = ? AND COALESCE(archive, 0) = 0 "
                    "ORDER BY id_document", (matched,)):
                pieces.append(dict(id_document=r['id_document'], nom=r['nom_fichier'] or str(r['id_document']),
                                   famille='flux', origine=_ORIGINES['loyer'], retirable=False))
    else:
        dep = conn.execute("SELECT id_ligne_bancaire FROM depenses WHERE id_depense = ?",
                           (id_entite,)).fetchone()
        id_ligne = (dep['id_ligne_bancaire'] or '') if dep else ''
        if id_ligne:
            pieces += _propres(conn, 'ligne_bancaire', id_ligne, origine='ligne_bancaire')
    return pieces

def pieces_de(type_entite, ids):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        return {i: pieces_visibles(type_entite, i, conn=conn) for i in ids if i}

def deposer_piece(type_entite, id_entite, fichier):
    """Documentation retirée de la version publique."""
    from helpers import save_uploaded_file, secure_filename
    if type_entite not in TYPES_OPERATION:
        raise OperationIntrouvable(type_entite)
    with get_db_context() as conn:
        op = _operation(conn, type_entite, id_entite)
    if not op:
        raise OperationIntrouvable(id_entite)
    if not fichier or not getattr(fichier, 'filename', ''):
        raise DepotRefuse('Aucun fichier choisi.')
    try:
        nom, chemin = save_uploaded_file(fichier, RACINE_PIECES, _annee(op['jour']))
    except ValueError as exc:
        raise DepotRefuse(message_pour_utilisateur(exc))
    if not chemin:
        raise DepotRefuse("Type de fichier non autorisé (PDF, image, Word, Excel ou texte).")
    nom_sur = secure_filename(nom) or os.path.basename(chemin)
    identifiant = 'PJ-' + uuid.uuid4().hex[:12].upper()
    try:
        with get_db_context(commit=True) as conn:
            conn.execute(
                """INSERT INTO documents (id_document, type_entite, id_entite, type_document,
                       nom_fichier, statut, chemin_fichier, nom_affiche, archive, date_indexation)
                   VALUES (?, ?, ?, ?, ?, 'Valide', ?, ?, 0, datetime('now'))""",
                (identifiant, type_entite, id_entite, TYPE_DOCUMENT,
                 os.path.basename(chemin), chemin.replace('\\', '/'), nom_sur))
    except Exception:

        try:
            from helpers import chemin_document_confine
            os.remove(chemin_document_confine(chemin))
        except (OSError, ValueError):
            pass
        raise
    return identifiant

def piece_lisible(id_document):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    with get_db_context() as conn:
        doc = conn.execute(
            f"""SELECT d.chemin_fichier, d.nom_affiche, d.nom_fichier FROM documents d
                 WHERE d.id_document = ? AND d.type_entite IN ('depense', 'ligne_bancaire')
                   AND d.type_document = ? AND {_FILTRE_ACTIF}""",
            (id_document, TYPE_DOCUMENT)).fetchone()
    if not doc:
        raise LookupError(id_document)
    try:
        chemin = chemin_document_confine(doc['chemin_fichier'] or '')
    except ValueError:
        raise PermissionError(id_document)
    if not os.path.isfile(chemin):
        raise LookupError(id_document)
    return chemin, doc['nom_affiche'] or doc['nom_fichier']

def retirer_piece(id_document):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            """UPDATE documents SET statut = 'Archivé', archive = 1, date_archive = date('now')
                 WHERE id_document = ? AND type_entite IN ('depense', 'ligne_bancaire')
                   AND type_document = ? AND COALESCE(archive, 0) = 0
                   AND COALESCE(statut, '') NOT IN ('Archivé', 'Archive')""",
            (id_document, TYPE_DOCUMENT))
        return cur.rowcount > 0

_MOIS_EN_LETTRES = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre',
                    'novembre', 'décembre')

def _mois_en_lettres(mois):
    """Documentation retirée de la version publique."""
    try:
        annee, numero = str(mois or '')[:7].split('-')
        return f"{_MOIS_EN_LETTRES[int(numero) - 1]} {int(annee)}"
    except (ValueError, IndexError):
        return str(mois or '')

def _lien_loyer(conn, id_transaction):
    flux = conn.execute(
        "SELECT f.mois_facturation, f.archive, l.identite_complete FROM flux_financiers f "
        "LEFT JOIN locataires l ON l.id_locataire = f.id_locataire WHERE f.id_transaction = ?",
        (id_transaction,)).fetchone()
    if flux is None:
        return None
    return {'genre': 'loyer', 'id': id_transaction, 'archive': int(flux['archive'] or 0),
            'libelle': f"loyer de {_mois_en_lettres(flux['mois_facturation'])} de {flux['identite_complete'] or 'ce locataire'}"}

def _date_en_francais(iso):
    """Documentation retirée de la version publique."""
    morceaux = str(iso or '')[:10].split('-')
    return '/'.join(reversed(morceaux)) if len(morceaux) == 3 and all(m.isdigit() for m in morceaux) else str(iso or '')

def _libelle_regularisation(conn, id_reg):
    """Documentation retirée de la version publique."""
    reg = conn.execute("SELECT r.annee, l.identite_complete FROM regularisations_charges r "
                       "LEFT JOIN locataires l ON l.id_locataire = r.id_locataire WHERE r.id_reg = ?", (id_reg,)).fetchone()
    if reg is None:
        return f"la régularisation de charges, repérée seulement par sa référence « {id_reg} »"
    return f"la régularisation de charges de {reg['annee']} de {reg['identite_complete'] or 'ce locataire'}"

def _libelle_autre_piece(conn, type_origine, id_origine):
    """Documentation retirée de la version publique."""
    if type_origine == 'flux_loyer_attendu':
        lien = _lien_loyer(conn, id_origine)
        if lien is not None:
            return 'le ' + lien['libelle']
    elif type_origine == 'appel_fonds_syndic':
        dep = conn.execute("SELECT libelle, montant, archive FROM depenses WHERE id_depense = ?", (id_origine,)).fetchone()
        if dep is not None:
            return 'la ' + _libelle_depense(dep)
    return f"une autre pièce, repérée seulement par sa référence « {id_origine} »"

def liens_ligne_releve(id_ligne, conn=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        with get_db_context() as conn_propre:
            return liens_ligne_releve(id_ligne, conn_propre)
    ligne = conn.execute("SELECT statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?",
                         (id_ligne,)).fetchone()
    if ligne is None:
        return []
    liens, vus = [], set()

    def ajouter(lien):
        cle = (lien['genre'], lien['id'], lien.get('type_origine'))
        if cle not in vus:
            vus.add(cle)
            liens.append(lien)

    for brut in (ligne['id_transaction'], ligne['id_transaction_matched']):
        identifiant = str(brut or '').strip()
        if not identifiant:
            continue
        lien = _lien_loyer(conn, identifiant)
        if lien is None:
            dep = conn.execute("SELECT libelle, montant, archive FROM depenses WHERE id_depense = ?",
                               (identifiant,)).fetchone()
            if dep is not None and not int(dep['archive'] or 0):
                lien = {'genre': 'depense', 'id': identifiant, 'libelle': _libelle_depense(dep)}
            else:
                lien = {'genre': 'incoherent', 'id': identifiant,
                        'libelle': ('une dépense archivée' if dep is not None
                                    else "un élément qui n'existe plus (un loyer ou une dépense, repéré seulement par sa "
                                         f"référence « {identifiant} »)")}
        ajouter(lien)
    for dep in conn.execute("SELECT id_depense, libelle, montant FROM depenses WHERE id_ligne_bancaire = ? "
                            "AND COALESCE(archive, 0) = 0 ORDER BY id_depense", (id_ligne,)).fetchall():
        ajouter({'genre': 'depense', 'id': dep['id_depense'], 'libelle': _libelle_depense(dep)})

    for r in conn.execute("SELECT id_origine, type_origine, 0 AS paiement, id_rapprochement AS rang, 0 AS montant "
                          "FROM rapprochements WHERE type_flux = 'releve_bancaire' AND id_flux = ? "
                          "UNION ALL SELECT id_reg, '', 1, id, montant FROM regularisation_paiements "
                          "WHERE id_ligne_bancaire = ? AND date_annulation = '' "

                          "UNION ALL SELECT fa.id_depense, fa.nature, 2, fa.id, d.montant FROM frais_avances fa "
                          "JOIN depenses d ON d.id_depense = fa.id_depense "
                          "WHERE fa.id_ligne_bancaire = ? AND fa.date_annulation = '' ORDER BY 3, 4",
                          (id_ligne, id_ligne, id_ligne)).fetchall():
        if r['paiement'] == 2:
            ajouter({'genre': 'paiement_frais', 'id': r['id_origine'], 'montant': r['montant'],
                     'nature': r['type_origine'], 'libelle': f"du frais avancé « {r['type_origine']} »"})
            continue
        if r['paiement']:
            reg = conn.execute("SELECT r.annee, l.identite_complete FROM regularisations_charges r "
                               "LEFT JOIN locataires l ON l.id_locataire = r.id_locataire WHERE r.id_reg = ?",
                               (r['id_origine'],)).fetchone()
            ajouter({'genre': 'paiement_regularisation', 'id': r['id_origine'], 'montant': r['montant'],
                     'libelle': _libelle_regularisation(conn, r['id_origine']),
                     'annee': reg['annee'] if reg else '', 'nom': (reg['identite_complete'] if reg else '') or 'ce locataire'})
            continue
        origine = r['type_origine'] or 'regularisation'
        ajouter({'genre': 'rapprochement', 'id': r['id_origine'], 'type_origine': origine,
                 'libelle': (_libelle_regularisation(conn, r['id_origine']) if origine == 'regularisation'
                             else "un rapprochement enregistré sur " + _libelle_autre_piece(conn, origine, r['id_origine']))})

    try:
        prelevements = conn.execute(
            "SELECT p.id, p.id_societe, p.montant_centimes, p.periode_debut, p.periode_fin FROM tva_prelevements p "
            "WHERE p.id_ligne_releve = ? AND p.annule_id IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM tva_prelevements c WHERE c.annule_id = p.id) ORDER BY p.id", (id_ligne,)).fetchall()
    except sqlite3.OperationalError as erreur:
        if 'no such table' not in str(erreur):
            raise
        prelevements = []
    for t in prelevements:
        montant = abs(int(t['montant_centimes'] or 0))
        debut, fin = ('/'.join(reversed(str(t[c] or '').split('-'))) for c in ('periode_debut', 'periode_fin'))
        ajouter({'genre': 'tva', 'id': t['id'], 'id_societe': t['id_societe'],
                 'libelle': f"prélèvement de TVA de {montant // 100},{montant % 100:02d} € (période du {debut} au {fin})"})
    for p in conn.execute("SELECT DISTINCT id_transaction FROM flux_paiements_details "
                          "WHERE SUBSTR(reference_paiement, -(LENGTH(?) + 1)) = '#' || ? ORDER BY id_transaction",
                          (id_ligne, id_ligne)).fetchall():
        lien_loyer = _lien_loyer(conn, p['id_transaction'])
        detail = conn.execute(
            "SELECT montant_paye, date_paiement FROM flux_paiements_details WHERE id_transaction = ? "
            "AND SUBSTR(reference_paiement, -(LENGTH(?) + 1)) = '#' || ? ORDER BY id LIMIT 1",
            (p['id_transaction'], id_ligne, id_ligne)).fetchone()
        montant = int(detail['montant_paye'] or 0)
        if lien_loyer is not None and ('loyer', p['id_transaction'], None) not in vus:

            ajouter({'genre': 'paiement', 'id': p['id_transaction'], 'archive': lien_loyer['archive'],
                     'libelle': f"paiement de {montant // 100},{montant % 100:02d} € enregistré sur le "
                                + lien_loyer['libelle']})
            continue
        ajouter(lien_loyer or
                {'genre': 'incoherent', 'id': p['id_transaction'],
                 'libelle': f"un paiement de {montant // 100},{montant % 100:02d} € du {_date_en_francais(detail['date_paiement'])} "
                            "d'un loyer qui n'existe plus"})
    if not liens and str(ligne['statut'] or '').startswith('Rapproché'):
        liens.append({'genre': 'statut', 'id': id_ligne, 'libelle': 'un loyer, une dépense ou une régularisation que rien ne désigne'})
    return liens

def paiement_du_rapprochement(conn, id_ligne, id_transaction):
    """Documentation retirée de la version publique."""
    from db.regularisation_paiements import SQL_PART_DU_RELEVE
    ligne = conn.execute(f"SELECT {SQL_PART_DU_RELEVE} AS montant, date_operation, id_transaction, "
                         "id_transaction_matched FROM releve_bancaire WHERE id_ligne = ?", (id_ligne,)).fetchone()

    if ligne is None or id_transaction not in (ligne['id_transaction'], ligne['id_transaction_matched']):
        return None
    references = (f'Rapprochement manuel #{id_ligne}', f'Rapprochement auto #{id_ligne}')
    candidats = conn.execute("SELECT * FROM flux_paiements_details WHERE id_transaction = ? AND reference_paiement IN (?, ?)",
                             (id_transaction, *references)).fetchall()
    if len(candidats) != 1:
        return None
    paiement = dict(candidats[0])

    try:
        montant_ligne = int(ligne['montant'])
    except (TypeError, ValueError):
        return None

    if (paiement['mode_paiement'] != 'Virement bancaire' or int(paiement['montant_paye']) != montant_ligne
            or str(paiement['date_paiement'] or '')[:10] != str(ligne['date_operation'] or '')[:10]
            or len(str(ligne['date_operation'] or '')) < 10):
        return None
    if _marquer_paye_remplace(conn, id_ligne, id_transaction):
        return None
    return paiement

def paiement_remplacant_marquer_paye(conn, id_ligne, id_transaction):
    """Documentation retirée de la version publique."""
    candidats = conn.execute("SELECT * FROM flux_paiements_details WHERE id_transaction = ? AND reference_paiement IN (?, ?)",
                             (id_transaction, f'Rapprochement manuel #{id_ligne}', f'Rapprochement auto #{id_ligne}')).fetchall()
    if len(candidats) == 1 and _marquer_paye_remplace(conn, id_ligne, id_transaction):
        return dict(candidats[0])
    return None

def _marquer_paye_remplace(conn, id_ligne, id_transaction):
    """Documentation retirée de la version publique."""
    return conn.execute(
        "SELECT 1 FROM journal_audit WHERE type_action = 'paiement_marquer_paye_remplace' AND entite_id = ? "
        "AND description LIKE ?", (str(id_transaction), f'%remplacé par la ligne bancaire {id_ligne} :%')).fetchone() is not None

def _libelle_depense(dep):
    try:
        montant = abs(int(dep['montant'] or 0))
    except (TypeError, ValueError):
        return f"dépense « {dep['libelle'] or 'sans libellé'} »"
    return f"dépense « {dep['libelle'] or 'sans libellé'} » de {montant // 100},{montant % 100:02d} €"

def points_a_verifier_banque(id_societe=None, conn=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        with get_db_context() as conn_propre:
            return points_a_verifier_banque(id_societe, conn_propre)
    filtre_l, filtre_d, params_l, params_d = '', '', [], []
    filtre_r, params_r = '', []
    if id_societe:
        filtre_r = " AND b.id_societe = ?"
        params_r = [id_societe]
        filtre_l = " AND b.id_societe = ?"
        params_l = [id_societe]
        filtre_d = " AND d.id_societe = ?"
        params_d = [id_societe]
    loyers = [{'id': r['id_transaction'],
               'libelle': f"loyer de {_mois_en_lettres(r['mois_facturation'])} de {r['identite_complete'] or 'ce locataire'}"}
              for r in conn.execute(
        "SELECT f.id_transaction, f.mois_facturation, l.identite_complete FROM flux_financiers f "
        "JOIN locataires l ON l.id_locataire = f.id_locataire LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte "
        "WHERE f.rapproche = 1 AND COALESCE(f.archive, 0) = 0 "
        "AND NOT EXISTS (SELECT 1 FROM releve_bancaire rb WHERE rb.id_transaction = f.id_transaction "
        "OR rb.id_transaction_matched = f.id_transaction)" + filtre_l + " ORDER BY f.mois_facturation, f.id_transaction",
        params_l).fetchall()]
    depenses = [{'id': r['id_depense'], 'libelle': _libelle_depense(r)} for r in conn.execute(
        "SELECT d.id_depense, d.libelle, d.montant FROM depenses d WHERE d.rapproche = 1 AND COALESCE(d.archive, 0) = 0 "
        "AND NOT EXISTS (SELECT 1 FROM releve_bancaire rb WHERE rb.id_ligne = d.id_ligne_bancaire)"
        + filtre_d + " ORDER BY d.date_depense, d.id_depense", params_d).fetchall()]

    lignes = []
    for r in conn.execute(
            "SELECT b.id_ligne, b.date_operation, b.libelle, b.montant FROM releve_bancaire b "
            "WHERE SUBSTR(b.statut, 1, 9) = 'Rapproché' AND TRIM(COALESCE(b.id_transaction, '')) = '' "
            "AND TRIM(COALESCE(b.id_transaction_matched, '')) = '' "
            "AND NOT EXISTS (SELECT 1 FROM depenses d WHERE d.id_ligne_bancaire = b.id_ligne AND COALESCE(d.archive, 0) = 0) "
            "AND NOT EXISTS (SELECT 1 FROM rapprochements x WHERE x.type_flux = 'releve_bancaire' AND x.id_flux = b.id_ligne)"
            + filtre_r + " ORDER BY b.date_operation, b.id_ligne", params_r).fetchall():
        liens = liens_ligne_releve(r['id_ligne'], conn)
        if not liens or any(lien['genre'] != 'statut' for lien in liens):
            continue
        jour = str(r['date_operation'] or '')[:10].split('-')
        date_fr = '/'.join(reversed(jour)) if len(jour) == 3 else str(r['date_operation'] or '')
        try:
            montant = abs(int(r['montant'] or 0))
            texte_montant = f" de {montant // 100},{montant % 100:02d} €"
        except (TypeError, ValueError):
            texte_montant = ''
        lignes.append({'id': r['id_ligne'],
                       'libelle': f"ligne du {date_fr} « {r['libelle'] or 'sans libellé'} »{texte_montant}"})
    return {'loyers': loyers, 'depenses': depenses, 'lignes': lignes}
