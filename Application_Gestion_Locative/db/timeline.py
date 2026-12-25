"""Documentation retirée de la version publique."""
from datetime import date
import logging

from db.core import fetchall, fetchone

_logger = logging.getLogger(__name__)

_TYPES_EVENEMENT = {
    'acquisition': {
        'icone': 'bi-key-fill',
        'couleur': 'primary',
        'ordre': 0,
    },
    'travaux_debut': {
        'icone': 'bi-tools',
        'couleur': 'warning',
        'ordre': 10,
    },
    'travaux_fin': {
        'icone': 'bi-check-circle',
        'couleur': 'success',
        'ordre': 11,
    },
    'sinistre': {
        'icone': 'bi-exclamation-triangle-fill',
        'couleur': 'danger',
        'ordre': 20,
    },
    'bail_entree': {
        'icone': 'bi-box-arrow-in-right',
        'couleur': 'info',
        'ordre': 30,
    },
    'bail_sortie': {
        'icone': 'bi-box-arrow-right',
        'couleur': 'secondary',
        'ordre': 31,
    },
    'regularisation': {
        'icone': 'bi-calculator',
        'couleur': 'info',
        'ordre': 40,
    },
    'document_cle': {
        'icone': 'bi-file-earmark-text',
        'couleur': 'dark',
        'ordre': 50,
    },
    'vente_tentee': {
        'icone': 'bi-cash-stack',
        'couleur': 'warning',
        'ordre': 60,
    },
}

_TYPES_DOC_CLES = {
    'acte_notarie_acquisition',
    'attestation_propriete',
    'acte_acquisition',
    'acte_vente',
    'diagnostic_dpe',
    'dpe',
    'attestation_assurance_pno',
    'assurance_pno',
    'avis_taxe_fonciere',
    'compromis_vente',
    'promesse_vente',
    'mandat_vente',
}

_TYPES_DOC_ACQUISITION = {
    'acte_notarie_acquisition',
    'attestation_propriete',
    'acte_acquisition',
}

_TYPES_DOC_VENTE_TENTEE = {
    'compromis_vente',
    'promesse_vente',
    'mandat_vente',
}

def _formater_date_iso(valeur) -> str:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return ''
    s = str(valeur).strip()
    if not s:
        return ''

    if len(s) >= 10 and s[4] == '-' and s[7] == '-':
        return s[:10]
    return ''

def _formater_date_fr(iso: str) -> str:
    """Documentation retirée de la version publique."""
    if not iso or len(iso) < 10:
        return ''
    try:
        annee, mois, jour = iso[:10].split('-')
        return f"{jour}/{mois}/{annee}"
    except (ValueError, IndexError):
        return iso

def _libelle_document(doc: dict) -> str:
    """Documentation retirée de la version publique."""
    type_doc = (doc.get('type_document') or '').strip()
    nom = (doc.get('nom_fichier') or '').strip()
    mapping = {
        'diagnostic_dpe': 'DPE établi',
        'dpe': 'DPE établi',
        'attestation_assurance_pno': 'Attestation assurance PNO',
        'assurance_pno': 'Attestation assurance PNO',
        'avis_taxe_fonciere': 'Avis de taxe foncière',
        'acte_notarie_acquisition': 'Acte notarié d\'acquisition',
        'attestation_propriete': 'Attestation de propriété',
        'acte_acquisition': 'Acte d\'acquisition',
        'acte_vente': 'Acte de vente',
        'compromis_vente': 'Compromis de vente (tentative)',
        'promesse_vente': 'Promesse de vente (tentative)',
        'mandat_vente': 'Mandat de vente (tentative)',
    }
    libelle = mapping.get(type_doc, type_doc.replace('_', ' ').capitalize() if type_doc else 'Document')
    if nom:
        libelle = f"{libelle} — {nom}"
    return libelle

def _date_document(doc: dict) -> str:
    """Documentation retirée de la version publique."""
    for champ in ('date_emission', 'date_expiration', 'date_indexation'):
        d = _formater_date_iso(doc.get(champ))
        if d:
            return d

    annee = doc.get('annee_document')
    if annee and isinstance(annee, int) and annee > 0:
        return f"{annee}-01-01"
    return ''

def _vente_effective(id_bien: str) -> bool:
    """Documentation retirée de la version publique."""
    try:
        row = fetchone(
            """SELECT COUNT(*) AS c
                 FROM documents d
                 JOIN document_biens db ON db.id_document = d.id_document
                WHERE db.id_bien = ?
                  AND LOWER(d.type_document) IN ('acte_vente', 'acte_notarie_vente')
                  AND (d.archive = 0 OR d.archive IS NULL)""",
            (id_bien,)
        )
        return bool(row and (row.get('c') or 0) > 0)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("timeline/_vente_effective(%s): %s", id_bien, exc)
        return False

def _event(date_iso: str, type_event: str, libelle: str,
           details: str = '', lien: str = '') -> dict:
    """Documentation retirée de la version publique."""
    meta = _TYPES_EVENEMENT.get(type_event, {
        'icone': 'bi-circle', 'couleur': 'secondary', 'ordre': 99,
    })
    return {
        'date': date_iso,
        'date_fr': _formater_date_fr(date_iso),
        'type': type_event,
        'libelle': libelle,
        'details': details or '',
        'lien': lien or '',
        'icone': meta['icone'],
        'couleur': meta['couleur'],
        '_ordre_type': meta['ordre'],
    }

def get_timeline_bien(id_bien: str) -> list:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return []

    evenements: list[dict] = []

    try:
        rows_acq = fetchall(
            """SELECT d.id_document, d.type_document, d.nom_fichier,
                      d.date_emission, d.annee_document, d.date_indexation
                 FROM documents d
                 JOIN document_biens db ON db.id_document = d.id_document
                WHERE db.id_bien = ?
                  AND LOWER(d.type_document) IN (
                        'acte_notarie_acquisition',
                        'attestation_propriete',
                        'acte_acquisition')
                  AND (d.archive = 0 OR d.archive IS NULL)
                ORDER BY d.date_emission ASC, d.annee_document ASC""",
            (id_bien,)
        )
        if rows_acq:
            doc = dict(rows_acq[0])
            d_iso = _date_document(doc)
            if d_iso:
                evenements.append(_event(
                    d_iso,
                    'acquisition',
                    "Acquisition du bien",
                    details=_libelle_document(doc),
                    lien='',
                ))
    except Exception as exc:  # noqa: BLE001
        _logger.warning("timeline/acquisition(%s): %s", id_bien, exc)

    try:
        rows_trv = fetchall(
            """SELECT id_travaux, date_debut, date_fin, description,
                      prestataire, type_travaux, statut, montant_ttc
                 FROM travaux
                WHERE id_bien = ?
                ORDER BY date_debut ASC, id_travaux""",
            (id_bien,)
        )
        for t in (rows_trv or []):
            t = dict(t)
            desc = (t.get('description') or '').strip() or (t.get('type_travaux') or 'Travaux')
            prest = (t.get('prestataire') or '').strip()
            details_list = [s for s in (prest, (t.get('statut') or '')) if s]
            details = ' — '.join(details_list)

            d_debut = _formater_date_iso(t.get('date_debut'))
            d_fin = _formater_date_iso(t.get('date_fin'))

            if d_debut:
                evenements.append(_event(
                    d_debut,
                    'travaux_debut',
                    f"Début travaux — {desc}",
                    details=details,
                    lien='',
                ))
            if d_fin and d_fin != d_debut:
                evenements.append(_event(
                    d_fin,
                    'travaux_fin',
                    f"Fin travaux — {desc}",
                    details=details,
                    lien='',
                ))
    except Exception as exc:  # noqa: BLE001
        _logger.warning("timeline/travaux(%s): %s", id_bien, exc)

    try:
        rows_sin = fetchall(
            """SELECT id_sinistre, date_sinistre, nature, description,
                      assureur, statut, montant_indemnise
                 FROM sinistres
                WHERE id_bien = ?
                ORDER BY date_sinistre ASC, id_sinistre""",
            (id_bien,)
        )
        for s in (rows_sin or []):
            s = dict(s)
            d_iso = _formater_date_iso(s.get('date_sinistre'))
            if not d_iso:
                continue
            nature = (s.get('nature') or '').strip() or 'Sinistre'
            assureur = (s.get('assureur') or '').strip()
            statut = (s.get('statut') or '').strip()
            details = ' — '.join(x for x in (assureur, statut) if x)
            evenements.append(_event(
                d_iso,
                'sinistre',
                f"Sinistre — {nature}",
                details=details,
                lien='',
            ))
    except Exception as exc:  # noqa: BLE001
        _logger.warning("timeline/sinistres(%s): %s", id_bien, exc)

    try:
        rows_loc = fetchall(
            """SELECT id_locataire, identite_complete,
                      date_entree_bail, date_expiration_bail,
                      statut_locataire
                 FROM locataires
                WHERE id_bien_affecte = ?
                ORDER BY date_entree_bail ASC, id_locataire""",
            (id_bien,)
        )
        for l in (rows_loc or []):
            l = dict(l)
            nom = (l.get('identite_complete') or '').strip() or l.get('id_locataire', '')
            d_entree = _formater_date_iso(l.get('date_entree_bail'))
            d_sortie = _formater_date_iso(l.get('date_expiration_bail'))
            statut = (l.get('statut_locataire') or '').strip()
            id_loc = l.get('id_locataire', '')
            lien_loc = f"/locataires/{id_loc}/modifier" if id_loc else ''

            if d_entree:
                evenements.append(_event(
                    d_entree,
                    'bail_entree',
                    f"Entrée locataire — {nom}",
                    details=f"Bail {statut}".strip(),
                    lien=lien_loc,
                ))

            if d_sortie and statut and statut.lower() == 'sorti':
                evenements.append(_event(
                    d_sortie,
                    'bail_sortie',
                    f"Sortie locataire — {nom}",
                    details='',
                    lien=lien_loc,
                ))
    except Exception as exc:  # noqa: BLE001
        _logger.warning("timeline/baux(%s): %s", id_bien, exc)

    try:
        rows_reg = fetchall(
            """SELECT r.id_reg, r.annee, r.date_reg, r.ecart, r.statut,
                      l.identite_complete
                 FROM regularisations_charges r
                 JOIN locataires l ON l.id_locataire = r.id_locataire
                WHERE l.id_bien_affecte = ?
                ORDER BY r.annee ASC, r.date_reg ASC""",
            (id_bien,)
        )
        for r in (rows_reg or []):
            r = dict(r)
            d_iso = _formater_date_iso(r.get('date_reg'))
            annee = r.get('annee') or 0

            if not d_iso and annee:
                d_iso = f"{int(annee)}-12-31"
            if not d_iso:
                continue
            nom = (r.get('identite_complete') or '').strip()
            libelle_base = f"Régularisation charges {annee}" if annee else "Régularisation charges"
            libelle = f"{libelle_base} — {nom}" if nom else libelle_base
            ecart = r.get('ecart') or 0
            details = f"Écart : {ecart / 100:.2f} €".replace('.', ',') if ecart else (r.get('statut') or '')
            evenements.append(_event(
                d_iso,
                'regularisation',
                libelle,
                details=details,
                lien='',
            ))
    except Exception as exc:  # noqa: BLE001
        _logger.warning("timeline/regularisations(%s): %s", id_bien, exc)

    try:
        for p in fetchall(
            """SELECT p.date_paiement, p.sens, p.montant, r.annee, l.identite_complete
                 FROM regularisation_paiements p
                 JOIN regularisations_charges r ON r.id_reg = p.id_reg
                 JOIN locataires l ON l.id_locataire = r.id_locataire
                WHERE l.id_bien_affecte = ? AND p.date_annulation = ''
                ORDER BY p.date_paiement, p.id""",
            (id_bien,)
        ):
            nom = (p['identite_complete'] or '').strip()
            libelle = f"Régularisation {p['annee']} {'payée' if p['sens'] == 'recu' else 'rendue'}"
            evenements.append(_event(
                p['date_paiement'],
                'regularisation',
                f"{libelle} — {nom}" if nom else libelle,
                details=f"{p['montant'] / 100:.2f} €".replace('.', ','),
                lien='',
            ))
    except Exception as exc:  # noqa: BLE001
        _logger.warning("timeline/paiements de regularisation(%s): %s", id_bien, exc)

    try:
        placeholders = ','.join('?' * len(_TYPES_DOC_CLES))
        rows_doc = fetchall(
            f"""SELECT d.id_document, d.type_document, d.nom_fichier,
                       d.date_emission, d.date_indexation, d.annee_document
                  FROM documents d
                  JOIN document_biens db ON db.id_document = d.id_document
                 WHERE db.id_bien = ?
                   AND LOWER(d.type_document) IN ({placeholders})
                   AND (d.archive = 0 OR d.archive IS NULL)
                 ORDER BY d.date_emission ASC, d.id_document""",
            (id_bien, *list(_TYPES_DOC_CLES))
        )
        vente_finale = _vente_effective(id_bien)
        for doc in (rows_doc or []):
            doc = dict(doc)
            type_doc_norm = (doc.get('type_document') or '').lower().strip()

            if type_doc_norm in _TYPES_DOC_ACQUISITION:
                continue
            d_iso = _date_document(doc)
            if not d_iso:
                continue

            if type_doc_norm in _TYPES_DOC_VENTE_TENTEE and not vente_finale:
                evenements.append(_event(
                    d_iso,
                    'vente_tentee',
                    _libelle_document(doc),
                    details="Aucun acte de vente final enregistré",
                    lien='',
                ))
            else:
                evenements.append(_event(
                    d_iso,
                    'document_cle',
                    _libelle_document(doc),
                    details='',
                    lien='',
                ))
    except Exception as exc:  # noqa: BLE001
        _logger.warning("timeline/documents(%s): %s", id_bien, exc)

    evenements.sort(key=lambda e: (e['date'], e.get('_ordre_type', 99)))

    for ev in evenements:
        ev.pop('_ordre_type', None)

    return evenements
