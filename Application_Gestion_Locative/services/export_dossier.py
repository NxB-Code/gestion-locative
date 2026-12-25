"""Documentation retirée de la version publique."""
import csv
import io
import logging
import os
import zipfile
from datetime import datetime

from flask import current_app, render_template, request

from db import core as db_core
from db.core import fetchall, fetchone
from db.documents import get_documents_par_bien, get_documents_par_locataire
from db.entites import get_societe
from db.timeline import get_timeline_bien
from db.alertes import calculer_completude_bien
from pdf_service import calculer_code_verification, generer_qr_authenticite, html_vers_pdf
from routes.documents import _chemin_est_autorise, _reloger_chemin_piece

_logger = logging.getLogger(__name__)

STATUTS_PREUVE = ('present', 'manquant', 'incertain', 'non_evaluable')

_LIBELLES_PREUVE = {
    'present': 'present',
    'manquant': 'manquant',
    'incertain': 'incertain',
    'non_evaluable': 'non evaluable',
}

_MESSAGE_PRUDENCE_PREUVE = (
    "Export automatique en lecture seule, construit a partir des rattachements "
    "connus dans le logiciel. Il ne vaut pas preuve exhaustive, avis juridique "
    "ou validation fiscale. Les pieces manquantes, incertaines ou non evaluables "
    "doivent etre controlees humainement."
)

def _date_fr(iso: str) -> str:
    """Documentation retirée de la version publique."""
    if not iso:
        return ''
    s = str(iso).strip()
    if len(s) < 10 or s[4] != '-' or s[7] != '-':
        return ''
    try:
        a, m, j = s[:10].split('-')
        return f"{j}/{m}/{a}"
    except (ValueError, IndexError):
        return ''

def _nom_fichier_securise(nom: str, fallback: str = 'document') -> str:
    """Documentation retirée de la version publique."""
    if not nom:
        return fallback
    mauvais = '\\/:*?"<>|\r\n\t'
    resultat = ''.join(c if c not in mauvais else '_' for c in str(nom))
    resultat = resultat.strip().strip('.')
    return resultat or fallback

def _nom_unique_dans_archive(noms_utilises: set, nom_propose: str) -> str:
    """Documentation retirée de la version publique."""
    if nom_propose not in noms_utilises:
        noms_utilises.add(nom_propose)
        return nom_propose
    base, ext = os.path.splitext(nom_propose)
    i = 1
    while True:
        candidat = f"{base}_{i}{ext}"
        if candidat not in noms_utilises:
            noms_utilises.add(candidat)
            return candidat
        i += 1
        if i > 10000:
            raise RuntimeError("Impossible de générer un nom unique")

def _document_est_archive(doc: dict) -> bool:
    return str(doc.get('archive') or 0) in ('1', 'True', 'true') or (doc.get('statut') or '') == 'Archive'

def _precision_date_document(doc: dict) -> str:
    if (doc.get('date_emission') or '').strip():
        return 'date_emission'
    if doc.get('annee_document') not in (None, ''):
        return 'annee_document'
    return 'non_renseignee'

def _resoudre_chemin_physique(doc: dict) -> str | None:
    """Documentation retirée de la version publique."""
    candidats = []
    chemin_abs = (doc.get('chemin_fichier_absolu') or '').strip()
    if chemin_abs:
        candidats.append(_reloger_chemin_piece(chemin_abs))

    chemin_rel = (doc.get('chemin_fichier') or '').strip()
    if chemin_rel:
        if os.path.isabs(chemin_rel):
            candidats.append(_reloger_chemin_piece(chemin_rel))
        else:
            candidats.append(os.path.join(db_core.UPLOAD_DIR, chemin_rel))

    for chemin in candidats:
        if not _chemin_est_autorise(chemin):
            continue
        chemin_resolu = os.path.realpath(os.path.abspath(chemin))
        if os.path.isfile(chemin_resolu):
            return chemin_resolu
    return None

def _enrichir_documents_export(documents: list, origine_defaut: str = '') -> list:
    """Documentation retirée de la version publique."""
    resultat = []
    for row in documents or []:
        d = dict(row)
        d['date_emission_fr'] = _date_fr(d.get('date_emission') or '')
        d['date_expiration_fr'] = _date_fr(d.get('date_expiration') or '')
        d['_chemin_resolu'] = _resoudre_chemin_physique(d)
        d['archive_signalee'] = 'oui' if _document_est_archive(d) else 'non'
        d['date_precision'] = _precision_date_document(d)
        d['origine_relation'] = d.get('origine_relation') or origine_defaut
        resultat.append(d)
    return resultat

def _collecter_documents_bien(id_bien: str) -> list:
    """Documentation retirée de la version publique."""
    return _enrichir_documents_export(get_documents_par_bien(id_bien) or [], 'document_biens')

def _collecter_pieces_depenses_bien(id_bien: str) -> list:
    """Documentation retirée de la version publique."""
    from db.pieces_operations import pieces_visibles
    operations = {}
    with db_core.get_db_context() as conn:
        for dep in conn.execute(
                "SELECT id_depense, date_depense, libelle, montant FROM depenses "
                "WHERE id_bien = ? AND COALESCE(archive, 0) = 0 ORDER BY date_depense, id_depense", (id_bien,)):
            for piece in pieces_visibles('depense', dep['id_depense'], conn=conn):
                if piece['famille'] == 'documents':
                    operations.setdefault(piece['id_document'], {
                        'type': 'depense', 'id': dep['id_depense'], 'date': dep['date_depense'] or '',
                        'libelle': dep['libelle'] or '', 'montant': int(dep['montant'] or 0)})
        for tra in conn.execute(
                "SELECT id_travaux, date_debut, date_fin, date_paiement, description, montant_ttc FROM travaux "
                "WHERE id_bien = ? AND COALESCE(archive, 0) = 0 ORDER BY id_travaux", (id_bien,)).fetchall():
            for doc in conn.execute(
                    "SELECT id_document FROM documents WHERE type_entite = 'travaux' AND id_entite = ? "
                    "AND COALESCE(archive, 0) = 0 AND COALESCE(statut, '') NOT IN ('Archivé', 'Archive') "
                    "ORDER BY id_document", (tra['id_travaux'],)):
                operations.setdefault(doc['id_document'], {
                    'type': 'travaux', 'id': tra['id_travaux'],
                    'date': tra['date_paiement'] or tra['date_fin'] or tra['date_debut'] or '',
                    'libelle': tra['description'] or '', 'montant': int(tra['montant_ttc'] or 0)})
        lignes = []
        for id_document, operation in operations.items():
            doc = conn.execute("SELECT * FROM documents WHERE id_document = ?", (id_document,)).fetchone()
            if doc:
                ligne = dict(doc)
                ligne['_operation'] = operation
                lignes.append(ligne)
    lignes.sort(key=lambda d: (d['_operation']['date'], d['_operation']['id'], d['id_document']))
    enrichies = _enrichir_documents_export(lignes, 'pieces_depenses')
    for enrichie, source in zip(enrichies, lignes):
        enrichie['_operation'] = source['_operation']
    return enrichies

def _collecter_documents_locataire(id_locataire: str) -> list:
    """Documentation retirée de la version publique."""
    return _enrichir_documents_export(
        get_documents_par_locataire(id_locataire) or [],
        'document_locataires',
    )

def _collecter_locataires_bien(id_bien: str) -> list:
    """Documentation retirée de la version publique."""
    rows = fetchall(
        """SELECT id_locataire, identite_complete,
                  date_entree_bail, date_expiration_bail,
                  statut_locataire, loyer_hc_bail, charges_bail
             FROM locataires
            WHERE id_bien_affecte = ?
            ORDER BY date_entree_bail ASC, id_locataire""",
        (id_bien,)
    )
    resultat = []
    for l in (rows or []):
        l = dict(l)
        l['date_entree_bail_fr'] = _date_fr(l.get('date_entree_bail') or '')
        l['date_expiration_bail_fr'] = _date_fr(l.get('date_expiration_bail') or '')
        resultat.append(l)
    return resultat

def _generer_readme(bien: dict, societe: dict | None,
                    documents: list, locataires: list,
                    timeline: list, completude: dict | None,
                    date_generation: str,
                    preuves: list | None = None,
                    pieces_depenses: list | None = None,
                    pieces_depenses_ecrites: list | None = None) -> str:
    """Documentation retirée de la version publique."""
    lignes = []
    lignes.append("=" * 78)
    lignes.append("DOSSIER BIEN — EXPORT DE SYNTHESE")
    lignes.append("=" * 78)
    lignes.append("")
    lignes.append(f"Identifiant bien     : {bien.get('id_bien') or ''}")
    lignes.append(f"Adresse              : {bien.get('adresse_complete') or '—'}")
    if societe:
        lignes.append(f"Societe proprietaire : {societe.get('nom_societe') or ''} ({societe.get('id_societe') or ''})")
        forme = societe.get('forme_juridique') or societe.get('type_societe') or ''
        if forme:
            lignes.append(f"Forme juridique      : {forme}")
        regime = societe.get('regime_fiscal') or ''
        if regime:
            lignes.append(f"Regime fiscal        : {regime}")
    lignes.append(f"Type de lot          : {bien.get('type_lot') or '—'}")
    lignes.append(f"Usage                : {bien.get('usage_bien') or '—'}")
    lignes.append(f"Surface              : {bien.get('surface_m2') or '—'} m²" if bien.get('surface_m2') else "Surface              : —")
    lignes.append(f"DPE                  : {bien.get('dpe_classe') or '—'}")
    lignes.append(f"Annee construction   : {bien.get('annee_construction') or '—'}")
    lignes.append(f"Date de generation   : {date_generation}")
    lignes.append("Nature export        : dossier documentaire exploitable, non exhaustif")
    lignes.append(f"Reserve              : {_MESSAGE_PRUDENCE_PREUVE}")
    lignes.append("")

    lignes.append("-" * 78)
    lignes.append("CONTENU DE L'ARCHIVE")
    lignes.append("-" * 78)
    lignes.append("")
    lignes.append("  README.txt                 Ce fichier")
    lignes.append("  fiche_bien_synthese.pdf    Synthese PDF (identification, completude,")
    lignes.append("                             locataires, timeline, liste documents)")
    lignes.append("  documents_index.csv        Index CSV des documents rattaches")
    lignes.append("  synthese_preuve.txt        Statuts present/manquant/incertain/non evaluable")
    lignes.append("  documents/                 Copies des fichiers physiques rattaches")
    lignes.append("                             via la liaison niveau 3 (N-N)")
    lignes.append("  Depenses/                  Pieces jointes des depenses et des travaux du bien")
    lignes.append("                             + index_pieces_depenses.csv")
    lignes.append("")

    if completude:
        lignes.append("-" * 78)
        lignes.append("COMPLETUDE DOCUMENTAIRE")
        lignes.append("-" * 78)
        lignes.append(f"  Pourcentage : {completude.get('pourcentage', 0)} % ({completude.get('niveau', '—')})")
        lignes.append(f"  Documents : {completude.get('documents_presents', 0)} / {completude.get('documents_attendus', 0)}")
        manquants = completude.get('liste_manquants') or []
        if manquants:
            lignes.append("  Manquants :")
            for m in manquants:
                lignes.append(f"    - {m}")
        lignes.append("")

    if preuves is not None:
        score_preuve = _score_preuve_items(preuves)
        lignes.append("-" * 78)
        lignes.append("STATUTS DE PREUVE")
        lignes.append("-" * 78)
        lignes.append(
            "  Presents: {present} | Manquants: {manquant} | Incertains: {incertain} | "
            "Non evaluables: {non_evaluable}".format(**score_preuve)
        )
        lignes.append("")
        manques = [p for p in preuves if p.get('statut_preuve') != 'present']
        if manques:
            lignes.append("  Manques / incertitudes / non evaluables :")
            for p in manques:
                lignes.append(
                    f"    - [{_LIBELLES_PREUVE.get(p.get('statut_preuve'), 'incertain')}] "
                    f"{p.get('libelle') or p.get('code') or '?'}"
                )
                if p.get('raison_preuve'):
                    lignes.append(f"      {p.get('raison_preuve')}")
        else:
            lignes.append("  Aucun manque signale par la checklist, sous reserve de controle humain.")
        lignes.append("")

    lignes.append("-" * 78)
    lignes.append(f"LOCATAIRES ({len(locataires)})")
    lignes.append("-" * 78)
    if locataires:
        for l in locataires:
            nom = l.get('identite_complete') or l.get('id_locataire') or '?'
            entree = l.get('date_entree_bail_fr') or '—'
            sortie = l.get('date_expiration_bail_fr') or '—'
            statut = l.get('statut_locataire') or '—'
            lignes.append(f"  - {nom} (entree {entree}, fin/sortie {sortie}) [{statut}]")
    else:
        lignes.append("  Aucun locataire enregistre.")
    lignes.append("")

    lignes.append("-" * 78)
    lignes.append(f"DOCUMENTS RATTACHES ({len(documents)})")
    lignes.append("-" * 78)
    if documents:
        nb_physiques = sum(1 for d in documents if d.get('_chemin_resolu'))
        lignes.append(f"  Dont fichiers physiques inclus : {nb_physiques}")
        lignes.append("")
        for d in documents:
            marqueur = "[OK]" if d.get('_chemin_resolu') else "[--]"
            type_doc = d.get('type_document') or '—'
            nom = d.get('nom_fichier') or (d.get('id_document') or '?')
            date_e = d.get('date_emission_fr') or '—'
            lignes.append(f"  {marqueur} {type_doc} — {nom} ({date_e})")
    else:
        lignes.append("  Aucun document rattache au bien.")
    lignes.append("")

    lignes.append("-" * 78)
    if pieces_depenses is None:
        lignes.append("PIECES DES DEPENSES ET DES TRAVAUX (collecte impossible)")
        lignes.append("-" * 78)
        lignes.append("  ATTENTION : les pieces des depenses n'ont pas pu etre collectees. Ce dossier est INCOMPLET.")
    else:
        ecrites = pieces_depenses_ecrites or []
        nb_copiees = sum(1 for chemin in ecrites if chemin)
        lignes.append(f"PIECES DES DEPENSES ET DES TRAVAUX ({len(pieces_depenses)})")
        lignes.append("-" * 78)
        if pieces_depenses:
            lignes.append(f"  Dont fichiers physiques inclus (dossier Depenses/) : {nb_copiees}")
            lignes.append("")
            for i, p in enumerate(pieces_depenses):
                op = p.get('_operation') or {}
                marqueur = "[OK]" if i < len(ecrites) and ecrites[i] else "[--]"
                lignes.append(
                    f"  {marqueur} {op.get('type') or '?'} {op.get('id') or '?'} ({op.get('date') or '—'}) — "
                    f"{p.get('nom_affiche') or p.get('nom_fichier') or p.get('id_document') or '?'}"
                )
        else:
            lignes.append("  Aucune piece jointe aux depenses ni aux travaux de ce bien.")
    lignes.append("")

    lignes.append("-" * 78)
    lignes.append(f"TIMELINE ({len(timeline)} evenements)")
    lignes.append("-" * 78)
    if timeline:
        for ev in timeline:
            lignes.append(f"  {ev.get('date_fr') or ev.get('date')} — {ev.get('libelle')}")
            if ev.get('details'):
                lignes.append(f"                      {ev.get('details')}")
    else:
        lignes.append("  Aucun evenement date.")
    lignes.append("")

    lignes.append("=" * 78)
    lignes.append("Fin du README — dossier genere automatiquement par le logiciel de gestion locative.")
    lignes.append("=" * 78)
    return "\n".join(lignes) + "\n"

def _generer_index_csv(documents: list) -> str:
    """Documentation retirée de la version publique."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=';', quoting=csv.QUOTE_MINIMAL)
    writer.writerow([
        'id_document', 'type_document', 'date_emission',
        'date_expiration', 'nom_fichier', 'type_lien',
        'fichier_present_archive', 'archive_signalee',
        'origine_relation', 'date_precision',
    ])
    for d in documents:
        writer.writerow([
            d.get('id_document') or '',
            d.get('type_document') or '',
            d.get('date_emission') or '',
            d.get('date_expiration') or '',
            d.get('nom_fichier') or '',
            d.get('type_lien') or '',
            'oui' if d.get('_chemin_resolu') else 'non',
            d.get('archive_signalee') or 'non',
            d.get('origine_relation') or '',
            d.get('date_precision') or '',
        ])
    return buffer.getvalue()

def _score_preuve_items(items: list) -> dict:
    score = {statut: 0 for statut in STATUTS_PREUVE}
    for item in items or []:
        statut = item.get('statut_preuve') or 'incertain'
        if statut not in score:
            statut = 'incertain'
        score[statut] += 1
    score['total'] = sum(score.values())
    return score

def _preuves_depuis_checklist_bien(checklist: dict | None) -> list:
    if not checklist:
        return []
    items = []
    for item in checklist.get('obligations_actives') or []:
        doc = item.get('document_principal') or {}
        items.append({
            'code': item.get('type_technique') or '',
            'libelle': item.get('label') or '',
            'statut_preuve': item.get('statut_preuve') or 'incertain',
            'raison_preuve': item.get('raison_preuve') or item.get('libelle_statut') or '',
            'id_document': doc.get('id_document') or '',
        })
    for item in checklist.get('non_applicables') or []:
        items.append({
            'code': item.get('type_technique') or '',
            'libelle': item.get('label') or '',
            'statut_preuve': item.get('statut_preuve') or 'non_evaluable',
            'raison_preuve': item.get('raison_preuve') or item.get('raison_non_applicable') or '',
            'id_document': '',
        })
    return items

def _preuves_depuis_dossier_locataire(dossier: dict | None) -> list:
    if not dossier:
        return []
    items = []
    for item in dossier.get('items') or []:
        sources = item.get('sources') or []
        ids_sources = [
            str(source.get('id') or '')
            for source in sources
            if source.get('id')
        ]
        items.append({
            'code': item.get('code') or '',
            'libelle': item.get('libelle') or '',
            'statut_preuve': item.get('statut_preuve') or 'incertain',
            'raison_preuve': item.get('raison_preuve') or item.get('justification') or '',
            'id_document': ', '.join(ids_sources),
        })
    return items

def _generer_synthese_preuve(perimetre: str, titre: str,
                             preuves: list, documents: list,
                             date_generation: str) -> str:
    score = _score_preuve_items(preuves)
    lignes = []
    lignes.append("=" * 78)
    lignes.append("SYNTHESE DES PREUVES")
    lignes.append("=" * 78)
    lignes.append(f"Perimetre            : {perimetre}")
    lignes.append(f"Objet                : {titre}")
    lignes.append(f"Date de generation   : {date_generation}")
    lignes.append(f"Reserve              : {_MESSAGE_PRUDENCE_PREUVE}")
    lignes.append("")
    lignes.append("-" * 78)
    lignes.append("COMPTEURS")
    lignes.append("-" * 78)
    lignes.append(f"  Present       : {score['present']}")
    lignes.append(f"  Manquant      : {score['manquant']}")
    lignes.append(f"  Incertain     : {score['incertain']}")
    lignes.append(f"  Non evaluable : {score['non_evaluable']}")
    lignes.append("")
    lignes.append("-" * 78)
    lignes.append("MANQUES ET INCERTITUDES")
    lignes.append("-" * 78)
    anomalies = [p for p in preuves or [] if p.get('statut_preuve') != 'present']
    if anomalies:
        for p in anomalies:
            lignes.append(
                f"  - [{_LIBELLES_PREUVE.get(p.get('statut_preuve'), 'incertain')}] "
                f"{p.get('libelle') or p.get('code') or '?'}"
            )
            if p.get('raison_preuve'):
                lignes.append(f"    {p.get('raison_preuve')}")
            if p.get('id_document'):
                lignes.append(f"    Document(s) source : {p.get('id_document')}")
    else:
        lignes.append("  Aucun manque signale par les controles existants.")
    lignes.append("")
    lignes.append("-" * 78)
    lignes.append("PIECES PRESENTES / RETENUES")
    lignes.append("-" * 78)
    presents = [p for p in preuves or [] if p.get('statut_preuve') == 'present']
    if presents:
        for p in presents:
            suffixe = f" ({p.get('id_document')})" if p.get('id_document') else ""
            lignes.append(f"  - {p.get('libelle') or p.get('code') or '?'}{suffixe}")
    else:
        lignes.append("  Aucune piece presente qualifiee par les controles existants.")
    lignes.append("")
    lignes.append("-" * 78)
    lignes.append("FICHIERS PHYSIQUES")
    lignes.append("-" * 78)
    inclus = [d for d in documents or [] if d.get('_chemin_resolu')]
    non_inclus = [d for d in documents or [] if not d.get('_chemin_resolu')]
    lignes.append(f"  Documents indexes             : {len(documents or [])}")
    lignes.append(f"  Fichiers inclus dans le ZIP   : {len(inclus)}")
    lignes.append(f"  Documents sans fichier inclus : {len(non_inclus)}")
    if non_inclus:
        lignes.append("  Non inclus physiquement :")
        for d in non_inclus:
            lignes.append(
                f"    - {d.get('id_document') or '?'} | {d.get('type_document') or '?'} | "
                f"{d.get('nom_fichier') or d.get('nom_affiche') or '?'}"
            )
    lignes.append("")
    lignes.append("=" * 78)
    lignes.append("Fin de la synthese.")
    lignes.append("=" * 78)
    return "\n".join(lignes) + "\n"

def _generer_readme_locataire(locataire: dict, bien: dict | None,
                              documents: list, preuves: list,
                              date_generation: str) -> str:
    lignes = []
    lignes.append("=" * 78)
    lignes.append("DOSSIER LOCATAIRE - EXPORT DE SYNTHESE")
    lignes.append("=" * 78)
    lignes.append("")
    lignes.append(f"Identifiant locataire : {locataire.get('id_locataire') or ''}")
    lignes.append(f"Bien affecte          : {locataire.get('id_bien_affecte') or ''}")
    if bien:
        lignes.append(f"Adresse               : {bien.get('adresse_complete') or ''}")
    lignes.append(f"Statut locataire      : {locataire.get('statut_locataire') or ''}")
    lignes.append(f"Date de generation    : {date_generation}")
    lignes.append("Nature export         : dossier documentaire exploitable, non exhaustif")
    lignes.append(f"Reserve               : {_MESSAGE_PRUDENCE_PREUVE}")
    lignes.append("")
    lignes.append("-" * 78)
    lignes.append("CONTENU DE L'ARCHIVE")
    lignes.append("-" * 78)
    lignes.append("  README.txt                 Ce fichier")
    lignes.append("  synthese_preuve.txt        Statuts present/manquant/incertain/non evaluable")
    lignes.append("  documents_index.csv        Index CSV des documents rattaches")
    lignes.append("  documents/                 Copies des fichiers physiques autorises")
    lignes.append("")
    score = _score_preuve_items(preuves)
    lignes.append("-" * 78)
    lignes.append("STATUTS DE PREUVE")
    lignes.append("-" * 78)
    lignes.append(
        "  Presents: {present} | Manquants: {manquant} | Incertains: {incertain} | "
        "Non evaluables: {non_evaluable}".format(**score)
    )
    lignes.append("")
    lignes.append("-" * 78)
    lignes.append(f"DOCUMENTS RATTACHES ({len(documents)})")
    lignes.append("-" * 78)
    if documents:
        nb_physiques = sum(1 for d in documents if d.get('_chemin_resolu'))
        lignes.append(f"  Dont fichiers physiques inclus : {nb_physiques}")
        for d in documents:
            marqueur = "[OK]" if d.get('_chemin_resolu') else "[--]"
            lignes.append(
                f"  {marqueur} {d.get('type_document') or '?'} - "
                f"{d.get('nom_fichier') or d.get('id_document') or '?'}"
            )
    else:
        lignes.append("  Aucun document rattache au locataire.")
    lignes.append("")
    lignes.append("=" * 78)
    lignes.append("Fin du README.")
    lignes.append("=" * 78)
    return "\n".join(lignes) + "\n"

DOSSIER_DEPENSES = 'Depenses'

def _ajouter_pieces_depenses_zip(zf: zipfile.ZipFile, pieces: list) -> list:
    """Documentation retirée de la version publique."""
    noms_utilises = set()
    ecrits = []
    tampon = io.StringIO()
    index = csv.writer(tampon, delimiter=';', quoting=csv.QUOTE_MINIMAL)
    index.writerow(['operation', 'id_operation', 'date', 'libelle', 'montant_centimes', 'id_document',
                    'type_document', 'nom_fichier', 'fichier_present_archive', 'chemin_dans_archive'])
    for d in pieces or []:
        op = d.get('_operation') or {}
        chemin_resolu = d.get('_chemin_resolu')
        dans_archive = ''
        if chemin_resolu and os.path.isfile(chemin_resolu):
            prefixe = ('Travaux_' if op.get('type') == 'travaux' else '') + f"{op.get('id') or 'operation'}_"
            nom = _nom_unique_dans_archive(
                noms_utilises, _nom_fichier_securise(prefixe + (os.path.basename(chemin_resolu) or 'piece')))
            try:
                with open(chemin_resolu, 'rb') as fh:
                    zf.writestr(f"{DOSSIER_DEPENSES}/{nom}", fh.read())
                dans_archive = f"{DOSSIER_DEPENSES}/{nom}"
            except (OSError, IOError) as exc:
                _logger.warning("export_dossier: piece de depense illisible id_doc=%s chemin=%r: %s",
                                d.get('id_document'), chemin_resolu, exc)
        ecrits.append(dans_archive)
        index.writerow([op.get('type') or '', op.get('id') or '', op.get('date') or '', op.get('libelle') or '',
                        op.get('montant') or 0, d.get('id_document') or '', d.get('type_document') or '',
                        d.get('nom_fichier') or '', 'oui' if dans_archive else 'non', dans_archive])
    zf.writestr(f"{DOSSIER_DEPENSES}/index_pieces_depenses.csv", tampon.getvalue().encode('utf-8-sig'))
    return ecrits

def _ajouter_documents_zip(zf: zipfile.ZipFile, documents: list) -> None:
    noms_utilises = set()
    for d in documents or []:
        chemin_resolu = d.get('_chemin_resolu')
        if not chemin_resolu or not os.path.isfile(chemin_resolu):
            continue
        nom_brut = os.path.basename(chemin_resolu) or d.get('nom_fichier') or f"{d.get('id_document') or 'document'}"
        nom_propre = _nom_fichier_securise(nom_brut)
        nom_archive = _nom_unique_dans_archive(noms_utilises, nom_propre)
        try:
            with open(chemin_resolu, 'rb') as fh:
                zf.writestr(f"documents/{nom_archive}", fh.read())
        except (OSError, IOError) as exc:
            _logger.warning(
                "export_dossier: lecture fichier echouee id_doc=%s chemin=%r: %s",
                d.get('id_document'), chemin_resolu, exc,
            )

def _generer_pdf_synthese(bien: dict, societe: dict | None,
                          documents: list, locataires: list,
                          timeline: list, completude: dict | None,
                          date_generation: str) -> bytes:
    """Documentation retirée de la version publique."""
    donnees_qr = {
        'type': 'synthese_dossier_bien',
        'id': bien.get('id_bien', ''),
        'id_societe': bien.get('id_societe', ''),
        'nb_documents': len(documents or []),
        'nb_locataires': len(locataires or []),
        'date_generation': date_generation,
    }
    base_url = request.url_root.rstrip('/')
    qr_base64 = generer_qr_authenticite(donnees_qr, current_app.secret_key, base_url)
    code_verification = calculer_code_verification(donnees_qr, current_app.secret_key)
    html = render_template(
        '_export_dossier_synthese_pdf.html',
        bien=bien,
        societe=societe,
        documents=documents,
        locataires=locataires,
        timeline=timeline,
        completude=completude,
        date_generation=date_generation,
        qr_base64=qr_base64,
        code_verification=code_verification,
    )
    return html_vers_pdf(html)

def generer_export_dossier_bien(id_bien: str) -> tuple[bytes, str]:
    """Documentation retirée de la version publique."""
    bien_row = fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,))
    if not bien_row:
        raise ValueError(f"Bien inconnu : {id_bien}")
    bien = dict(bien_row)

    societe = None
    if bien.get('id_societe'):
        try:
            soc_row = get_societe(bien['id_societe'])
            if soc_row:
                societe = dict(soc_row)
        except Exception as exc:  # noqa: BLE001
            _logger.warning("export_dossier/get_societe(%s): %s", bien.get('id_societe'), exc)

    documents = _collecter_documents_bien(id_bien)
    locataires = _collecter_locataires_bien(id_bien)

    try:
        timeline = get_timeline_bien(id_bien) or []
    except Exception as exc:  # noqa: BLE001
        _logger.warning("export_dossier/timeline(%s): %s", id_bien, exc)
        timeline = []

    try:
        completude = calculer_completude_bien(id_bien)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("export_dossier/completude(%s): %s", id_bien, exc)
        completude = None

    try:
        from services.checklist_documents import construire_checklist_bien
        checklist = construire_checklist_bien(id_bien)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("export_dossier/checklist(%s): %s", id_bien, exc)
        checklist = None
    preuves = _preuves_depuis_checklist_bien(checklist)

    date_generation = datetime.now().strftime('%d/%m/%Y %H:%M')

    try:
        pieces_depenses = _collecter_pieces_depenses_bien(id_bien)
    except Exception as exc:  # noqa: BLE001
        _logger.error("export_dossier/pieces_depenses(%s): %s", id_bien, exc)
        pieces_depenses = None

    synthese_preuve_txt = _generer_synthese_preuve(
        'bien',
        bien.get('adresse_complete') or bien.get('id_bien') or id_bien,
        preuves,
        documents,
        date_generation,
    )

    try:
        pdf_bytes = _generer_pdf_synthese(
            bien, societe, documents, locataires, timeline, completude,
            date_generation,
        )
    except Exception as exc:  # noqa: BLE001
        _logger.error("export_dossier/pdf(%s): %s", id_bien, exc)

        pdf_bytes = None

    index_csv = _generer_index_csv(documents)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        if pdf_bytes is not None:
            zf.writestr('fiche_bien_synthese.pdf', pdf_bytes)
        else:

            msg_fallback = (
                "Le PDF de synthèse n'a pas pu être généré (moteur PDF indisponible "
                "ou erreur de rendu). Consultez README.txt pour la synthèse texte.\n"
            )
            zf.writestr('fiche_bien_synthese.ERREUR.txt', msg_fallback.encode('utf-8'))

        zf.writestr('documents_index.csv', index_csv.encode('utf-8-sig'))
        zf.writestr('synthese_preuve.txt', synthese_preuve_txt.encode('utf-8'))

        noms_utilises = set()
        for d in documents:
            chemin_resolu = d.get('_chemin_resolu')
            if not chemin_resolu or not os.path.isfile(chemin_resolu):
                continue

            nom_brut = os.path.basename(chemin_resolu) or d.get('nom_fichier') or f"{d.get('id_document') or 'document'}"
            nom_propre = _nom_fichier_securise(nom_brut)
            nom_archive = _nom_unique_dans_archive(noms_utilises, nom_propre)
            try:
                with open(chemin_resolu, 'rb') as fh:
                    zf.writestr(f"documents/{nom_archive}", fh.read())
            except (OSError, IOError) as exc:
                _logger.warning(
                    "export_dossier: lecture fichier echouee id_doc=%s chemin=%r: %s",
                    d.get('id_document'), chemin_resolu, exc,
                )

        pieces_ecrites = _ajouter_pieces_depenses_zip(zf, pieces_depenses) if pieces_depenses is not None else []
        readme_txt = _generer_readme(
            bien, societe, documents, locataires, timeline, completude,
            date_generation, preuves=preuves,
            pieces_depenses=pieces_depenses, pieces_depenses_ecrites=pieces_ecrites,
        )
        zf.writestr('README.txt', readme_txt.encode('utf-8'))

    buffer.seek(0)
    zip_bytes = buffer.getvalue()

    id_bien_propre = _nom_fichier_securise(id_bien, fallback='bien')
    date_tag = datetime.now().strftime('%Y%m%d')
    nom_archive = f"dossier_{id_bien_propre}_{date_tag}.zip"
    return zip_bytes, nom_archive

def generer_export_dossier_locataire(id_locataire: str) -> tuple[bytes, str]:
    """Documentation retirée de la version publique."""
    loc_row = fetchone(
        """SELECT l.*, b.adresse_complete, b.id_societe
             FROM locataires l
             LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
            WHERE l.id_locataire = ?""",
        (id_locataire,),
    )
    if not loc_row:
        raise ValueError(f"Locataire inconnu : {id_locataire}")
    locataire = dict(loc_row)

    bien = None
    id_bien = (locataire.get('id_bien_affecte') or '').strip()
    if id_bien:
        bien_row = fetchone("SELECT * FROM biens WHERE id_bien = ?", (id_bien,))
        if bien_row:
            bien = dict(bien_row)

    documents = _collecter_documents_locataire(id_locataire)

    try:
        from services.dossier_legal import construire_dossier_legal_minimum
        dossier = construire_dossier_legal_minimum(id_locataire)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("export_dossier/dossier_legal(%s): %s", id_locataire, exc)
        dossier = None
    preuves = _preuves_depuis_dossier_locataire(dossier)

    date_generation = datetime.now().strftime('%d/%m/%Y %H:%M')
    readme_txt = _generer_readme_locataire(
        locataire,
        bien,
        documents,
        preuves,
        date_generation,
    )
    synthese_preuve_txt = _generer_synthese_preuve(
        'locataire',
        locataire.get('id_locataire') or id_locataire,
        preuves,
        documents,
        date_generation,
    )
    index_csv = _generer_index_csv(documents)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('README.txt', readme_txt.encode('utf-8'))
        zf.writestr('synthese_preuve.txt', synthese_preuve_txt.encode('utf-8'))
        zf.writestr('documents_index.csv', index_csv.encode('utf-8-sig'))
        _ajouter_documents_zip(zf, documents)

    buffer.seek(0)
    id_locataire_propre = _nom_fichier_securise(id_locataire, fallback='locataire')
    date_tag = datetime.now().strftime('%Y%m%d')
    nom_archive = f"dossier_locataire_{id_locataire_propre}_{date_tag}.zip"
    return buffer.getvalue(), nom_archive
