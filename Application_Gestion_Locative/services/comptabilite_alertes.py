"""Documentation retirée de la version publique."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from db.core import fetchall
from db.plancher import annee_plancher
from db.rapprochement_loyers import loyers_confirmes_par_un_virement
from db.ventilation_loyers import appel_affiche_flux, sql_appel_propre, sql_tva_figee, ventiler_chaine_locataire
from services.controle_bascule import alerte_pertinente_pour_mode_suivi

TOLERANCE_ECART_PCT_DEFAUT = 0.05

def _mode_suivi_sql(alias_b: str = "b", alias_s: str = "s") -> str:
    return (
        f"COALESCE(NULLIF({alias_b}.mode_suivi_override, ''), "
        f"{alias_s}.mode_suivi_defaut, 'suivi_complet')"
    )

def _alerte_visible(row: dict, categorie: str, type_signal: str) -> bool:
    return alerte_pertinente_pour_mode_suivi(
        (row or {}).get('mode_suivi') or 'suivi_complet',
        categorie,
        type_signal,
    )

def _safe_int(val) -> int:
    """Documentation retirée de la version publique."""
    if val is None:
        return 0
    try:
        return int(val)
    except (TypeError, ValueError):
        try:
            return int(float(val))
        except (TypeError, ValueError):
            return 0

def _row_to_dict(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    try:
        return dict(row)
    except Exception:
        return row

def _annee_courante() -> int:
    """Documentation retirée de la version publique."""
    a = datetime.now().year
    return max(a, annee_plancher())

def loyers_non_encaisses(id_societe: str = None, annee: int = None,
                          limite_jours: int = 30) -> list:
    """Documentation retirée de la version publique."""
    if annee is None:
        annee = _annee_courante()
    if annee < annee_plancher():
        annee = annee_plancher()

    annee_str = f"{annee:04d}"
    aujourd_hui = date.today()
    seuil_date = aujourd_hui - timedelta(days=int(limite_jours or 0))

    sql = f"""
        SELECT f.id_transaction, f.mois_facturation,
               f.loyer_hc_appele, f.charges_appelees, f.remise_base, f.remise_taxe,
               {sql_tva_figee('f')},
               f.total_appele, f.total_encaisse_reel,
               f.statut_paiement, f.date_encaissement,
               loc.id_locataire, loc.identite_complete,
               loc.id_bien_affecte AS id_bien,
               b.adresse_complete  AS bien_adresse,
               b.id_societe        AS id_societe,
               {_mode_suivi_sql()} AS mode_suivi
        FROM flux_financiers f
        LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
        LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien
        LEFT JOIN societes   s   ON b.id_societe = s.id_societe
        WHERE substr(f.mois_facturation, 1, 4) = ?
          AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) >= ?
          AND (f.archive = 0 OR f.archive IS NULL)
          AND COALESCE(b.gestion_deleguee, 0) = 0
    """
    params = [annee_str, annee_plancher()]
    if id_societe:
        sql += " AND b.id_societe = ?"
        params.append(id_societe)

    try:
        rows = fetchall(sql, tuple(params)) or []
    except Exception:
        rows = []

    resultat = []
    for r in rows:
        d = _row_to_dict(r) or {}
        if not _alerte_visible(d, 'loyers', 'relance'):
            continue
        attendu = appel_affiche_flux(d)
        ventilation = ventiler_chaine_locataire(d.get('id_locataire'))
        if ventilation is None:
            encaisse = _safe_int(d.get('total_encaisse_reel'))
            ecart = attendu - encaisse
        else:
            ligne = next((m for m in ventilation.mois if m.id_transaction == d.get('id_transaction')), None)
            if ligne is None:
                continue
            encaisse, ecart = ligne.impute, ligne.reste_loyer

        if attendu <= 0 or ecart <= 0:
            continue

        mois_fact = (d.get('mois_facturation') or '').strip()
        try:
            ech = date.fromisoformat(mois_fact + '-01')
        except (ValueError, TypeError):
            continue
        if ech > seuil_date:

            continue
        jours = (aujourd_hui - ech).days
        resultat.append({
            'id_flux': d.get('id_transaction', ''),
            'mois_facturation': mois_fact,
            'locataire': (d.get('identite_complete') or '').strip(),
            'id_locataire': d.get('id_locataire') or '',
            'bien': (d.get('bien_adresse') or '').strip(),
            'id_bien': d.get('id_bien') or '',
            'id_societe': d.get('id_societe') or '',
            'montant_attendu_centimes': attendu,
            'montant_encaisse_centimes': encaisse,
            'ecart_centimes': ecart,
            'jours_retard': jours,
        })

    resultat.sort(key=lambda x: (-x['jours_retard'], x['mois_facturation']))
    return resultat

def flux_non_rapproches(id_societe: str = None, annee: int = None) -> list:
    """Documentation retirée de la version publique."""
    if annee is None:
        annee = _annee_courante()
    if annee < annee_plancher():
        annee = annee_plancher()

    annee_str = f"{annee:04d}"

    sql_base = f"""
        SELECT f.id_transaction, f.mois_facturation,
               f.total_encaisse_reel, f.date_encaissement,
               loc.id_locataire, loc.identite_complete,
               loc.id_bien_affecte AS id_bien,
               b.adresse_complete  AS bien_adresse,
               b.id_societe        AS id_societe,
               {_mode_suivi_sql()} AS mode_suivi
        FROM flux_financiers f
        LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
        LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien
        LEFT JOIN societes   s   ON b.id_societe = s.id_societe
        WHERE substr(f.mois_facturation, 1, 4) = ?
          AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) >= ?
          AND COALESCE(f.total_encaisse_reel, 0) > 0
          AND COALESCE(f.rapproche, 0) = 0
          AND (f.archive = 0 OR f.archive IS NULL)
          AND COALESCE(b.gestion_deleguee, 0) = 0
    """
    sql_not_exists = """
          AND NOT EXISTS (
              SELECT 1
              FROM rapprochements rrf
              WHERE (
                    rrf.type_flux = 'flux_financier'
                AND rrf.id_flux   = f.id_transaction
              )
                 OR (
                    rrf.type_origine = 'flux_loyer_attendu'
                AND rrf.id_origine   = f.id_transaction
              )
          )
    """
    params = [annee_str, annee_plancher()]
    if id_societe:
        sql_base += " AND b.id_societe = ?"
        params.append(id_societe)

    try:
        rows = fetchall(sql_base + sql_not_exists, tuple(params)) or []
    except Exception as exc:

        if "no such table: rapprochements" in str(exc).lower():
            try:
                rows = fetchall(sql_base, tuple(params)) or []
            except Exception:
                rows = []
        else:
            rows = []

    lignes = [_row_to_dict(r) or {} for r in rows]
    confirmes = loyers_confirmes_par_un_virement(d.get('id_transaction') for d in lignes)
    resultat = []
    for d in lignes:
        if d.get('id_transaction') in confirmes or not _alerte_visible(d, 'operations', 'rapprochement_bancaire'):
            continue
        resultat.append({
            'id_flux': d.get('id_transaction', ''),
            'mois_facturation': (d.get('mois_facturation') or '').strip(),
            'locataire': (d.get('identite_complete') or '').strip(),
            'id_locataire': d.get('id_locataire') or '',
            'bien': (d.get('bien_adresse') or '').strip(),
            'id_bien': d.get('id_bien') or '',
            'id_societe': d.get('id_societe') or '',
            'montant_centimes': _safe_int(d.get('total_encaisse_reel')),
            'date_encaissement': d.get('date_encaissement') or '',
        })
    resultat.sort(key=lambda x: (x['mois_facturation'], x['id_flux']))
    return resultat

_TYPES_DOC_DECOMPTE_SYNDIC = (
    'decompte_charges_annuel',
    'decompte_charges_copropriete',
    'decompte_charges_proprietaire',
    'decompte_syndic',
)

def regul_sans_justificatif(id_societe: str = None, annee: int = None) -> list:
    """Documentation retirée de la version publique."""
    if annee is None:
        annee = _annee_courante()
    if annee < annee_plancher():
        annee = annee_plancher()

    sql = f"""
        SELECT r.id_reg, r.annee, r.id_locataire,
               r.charges_appelees, r.charges_reelles, r.ecart,
               r.statut, r.statut_rapprochement,
               r.chemin_decompte_syndic, r.id_syndic, r.id_gestionnaire,
               loc.identite_complete AS locataire_nom,
               loc.id_bien_affecte   AS id_bien,
               b.adresse_complete    AS bien_adresse,
               b.id_societe          AS id_societe,
               {_mode_suivi_sql()}   AS mode_suivi,
               syn.nom AS syndic_nom
        FROM regularisations_charges r
        LEFT JOIN locataires loc ON r.id_locataire = loc.id_locataire
        LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien
        LEFT JOIN societes   s   ON b.id_societe = s.id_societe
        LEFT JOIN syndics    syn ON r.id_syndic = syn.id_syndic
        WHERE r.annee >= ?
          AND r.annee = ?
          AND (r.archive = 0 OR r.archive IS NULL)
    """
    params = [annee_plancher(), annee]
    if id_societe:
        sql += " AND b.id_societe = ?"
        params.append(id_societe)

    try:
        rows = fetchall(sql, tuple(params)) or []
    except Exception:
        rows = []

    if not rows:
        return []

    biens_ids = list({(_row_to_dict(r) or {}).get('id_bien') for r in rows
                      if (_row_to_dict(r) or {}).get('id_bien')})
    syndics_ids = list({(_row_to_dict(r) or {}).get('id_syndic') for r in rows
                        if (_row_to_dict(r) or {}).get('id_syndic')})

    decompte_par_bien = set()
    decompte_par_syndic = set()
    if biens_ids:

        placeholders = ','.join('?' for _ in biens_ids)
        types_placeholders = ','.join('?' for _ in _TYPES_DOC_DECOMPTE_SYNDIC)
        sql_doc_bien = (
            f"SELECT DISTINCT id_entite FROM documents "
            f"WHERE type_entite = 'bien' "
            f"  AND (archive = 0 OR archive IS NULL) "
            f"  AND id_entite IN ({placeholders}) "
            f"  AND type_document IN ({types_placeholders})"
        )
        try:
            rows_doc = fetchall(sql_doc_bien,
                                 tuple(biens_ids) + tuple(_TYPES_DOC_DECOMPTE_SYNDIC)) or []
            decompte_par_bien = {(_row_to_dict(d) or {}).get('id_entite') for d in rows_doc}
        except Exception:
            decompte_par_bien = set()
    if syndics_ids:
        placeholders = ','.join('?' for _ in syndics_ids)
        types_placeholders = ','.join('?' for _ in _TYPES_DOC_DECOMPTE_SYNDIC)
        sql_doc_syn = (
            f"SELECT DISTINCT id_entite FROM documents "
            f"WHERE type_entite = 'syndic' "
            f"  AND (archive = 0 OR archive IS NULL) "
            f"  AND id_entite IN ({placeholders}) "
            f"  AND type_document IN ({types_placeholders})"
        )
        try:
            rows_doc = fetchall(sql_doc_syn,
                                 tuple(syndics_ids) + tuple(_TYPES_DOC_DECOMPTE_SYNDIC)) or []
            decompte_par_syndic = {(_row_to_dict(d) or {}).get('id_entite') for d in rows_doc}
        except Exception:
            decompte_par_syndic = set()

    resultat = []
    for r in rows:
        d = _row_to_dict(r) or {}
        if not _alerte_visible(d, 'loyers', 'regularisation_charges'):
            continue
        chemin = (d.get('chemin_decompte_syndic') or '').strip()
        idb = d.get('id_bien') or ''
        ids = d.get('id_syndic') or ''
        a_un_decompte = bool(chemin) or (idb in decompte_par_bien) or (ids in decompte_par_syndic)
        if a_un_decompte:
            continue
        resultat.append({
            'id_reg': d.get('id_reg', ''),
            'annee': _safe_int(d.get('annee')),
            'locataire': (d.get('locataire_nom') or '').strip(),
            'id_locataire': d.get('id_locataire') or '',
            'bien': (d.get('bien_adresse') or '').strip(),
            'id_bien': idb,
            'id_societe': d.get('id_societe') or '',
            'syndic': (d.get('syndic_nom') or '').strip(),
            'id_syndic': ids,
            'ecart_centimes': _safe_int(d.get('ecart')),
        })
    resultat.sort(key=lambda x: (x['annee'], x['id_reg']))
    return resultat

_TYPES_DOC_GESTIONNAIRE = (
    'releve_gestion',
    'compte_rendu_gerance',
    'cr_gestion',
    'rapport_gestion',
)

_TYPES_DOC_SYNDIC = (
    'appel_de_fonds',
    'appel_de_fonds_syndic',
    'facture_syndic',
    'decompte_syndic',
)

def _texte_depense_tiers(d: dict) -> str:
    return f"{d.get('fournisseur') or ''} {d.get('libelle') or ''}".lower()

def _classer_depense_tiers(d: dict) -> tuple[str, str]:
    """Documentation retirée de la version publique."""
    texte = _texte_depense_tiers(d)
    if 'audit conseil' in texte:
        return 'expert_comptable', 'Expert-comptable'
    if 'ownily' in texte or 'moneyspire' in texte:
        return 'logiciel', 'Logiciel'
    if 'cga' in texte or 'centre de gestion agree' in texte:
        return 'organisme_agree', 'CGA'
    if 'cygnus' in texte:
        return 'bien_cygnus', 'Copropriété sans décompte du syndic'

    indices_syndic = (
        'syndic', 'appel de fonds', 'appel fonds', 'charges copro',
        'copropriete', 'copropriété', 'syndicex', 'gerimmo', 'syndifictif',
        'sergic', 'immo de france',
    )
    if any(indice in texte for indice in indices_syndic):
        return 'paiement_syndic', 'Syndic'
    return 'depense_a_categoriser', 'A categoriser'

def paiements_tiers_sans_document(id_societe: str = None, annee: int = None) -> list:
    """Documentation retirée de la version publique."""
    if annee is None:
        annee = _annee_courante()
    if annee < annee_plancher():
        annee = annee_plancher()

    annee_str = f"{annee:04d}"

    sql_g = f"""
        SELECT v.id_versement, v.id_bien, v.date_versement,
               v.gestionnaire_nom, v.id_gestionnaire,
               v.montant_net_recu, v.pdf_cr_chemin,
               b.adresse_complete AS bien_adresse,
               b.id_societe       AS id_societe,
               {_mode_suivi_sql()} AS mode_suivi
        FROM versements_gestionnaire v
        LEFT JOIN biens b ON v.id_bien = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE substr(v.date_versement, 1, 4) = ?
          AND CAST(substr(v.date_versement, 1, 4) AS INTEGER) >= ?
    """
    params_g = [annee_str, annee_plancher()]
    if id_societe:
        sql_g += " AND b.id_societe = ?"
        params_g.append(id_societe)
    try:
        rows_g = fetchall(sql_g, tuple(params_g)) or []
    except Exception:
        rows_g = []

    gest_ids = list({(_row_to_dict(r) or {}).get('id_gestionnaire') for r in rows_g
                     if (_row_to_dict(r) or {}).get('id_gestionnaire')})
    docs_par_gest = set()
    if gest_ids:
        placeholders = ','.join('?' for _ in gest_ids)
        types_p = ','.join('?' for _ in _TYPES_DOC_GESTIONNAIRE)
        sql = (
            f"SELECT DISTINCT id_entite FROM documents "
            f"WHERE type_entite = 'gestionnaire' "
            f"  AND (archive = 0 OR archive IS NULL) "
            f"  AND id_entite IN ({placeholders}) "
            f"  AND type_document IN ({types_p})"
        )
        try:
            rows_doc = fetchall(sql, tuple(gest_ids) + tuple(_TYPES_DOC_GESTIONNAIRE)) or []
            docs_par_gest = {(_row_to_dict(x) or {}).get('id_entite') for x in rows_doc}
        except Exception:
            docs_par_gest = set()

    sql_s = f"""
        SELECT d.id_depense, d.id_bien, d.date_depense, d.montant,
               d.fournisseur, d.libelle,
               b.adresse_complete AS bien_adresse,
               b.id_societe       AS id_societe,
               {_mode_suivi_sql()} AS mode_suivi
        FROM depenses d
        LEFT JOIN biens b ON d.id_bien = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE substr(d.date_depense, 1, 4) = ?
          AND CAST(substr(d.date_depense, 1, 4) AS INTEGER) >= ?
          AND (d.categorie = 'Charges de copropriete' OR d.categorie = 'Charges de copropriété')
          AND (d.archive = 0 OR d.archive IS NULL)
    """
    params_s = [annee_str, annee_plancher()]
    if id_societe:
        sql_s += " AND d.id_societe = ?"
        params_s.append(id_societe)
    try:
        rows_s = fetchall(sql_s, tuple(params_s)) or []
    except Exception:
        rows_s = []

    biens_s = list({(_row_to_dict(r) or {}).get('id_bien') for r in rows_s
                    if (_row_to_dict(r) or {}).get('id_bien')})
    docs_par_bien_syndic = set()
    if biens_s:
        placeholders = ','.join('?' for _ in biens_s)
        types_p = ','.join('?' for _ in _TYPES_DOC_SYNDIC)
        sql = (
            f"SELECT DISTINCT id_entite FROM documents "
            f"WHERE type_entite = 'bien' "
            f"  AND (archive = 0 OR archive IS NULL) "
            f"  AND id_entite IN ({placeholders}) "
            f"  AND type_document IN ({types_p})"
        )
        try:
            rows_doc = fetchall(sql, tuple(biens_s) + tuple(_TYPES_DOC_SYNDIC)) or []
            docs_par_bien_syndic = {(_row_to_dict(x) or {}).get('id_entite') for x in rows_doc}
        except Exception:
            docs_par_bien_syndic = set()

    resultat = []
    for r in rows_g:
        d = _row_to_dict(r) or {}
        if not _alerte_visible(d, 'comptabilite', 'paiement_tiers'):
            continue
        chemin = (d.get('pdf_cr_chemin') or '').strip()
        gid = d.get('id_gestionnaire') or ''
        if chemin or (gid and gid in docs_par_gest):
            continue
        resultat.append({
            'type_paiement': 'versement_gestionnaire',
            'libelle_type': 'Gestionnaire',
            'id_paiement': d.get('id_versement', ''),
            'date': d.get('date_versement') or '',
            'tiers': (d.get('gestionnaire_nom') or '').strip(),
            'id_tiers': gid,
            'bien': (d.get('bien_adresse') or '').strip(),
            'id_bien': d.get('id_bien') or '',
            'id_societe': d.get('id_societe') or '',
            'montant_centimes': _safe_int(d.get('montant_net_recu')),
        })

    for r in rows_s:
        d = _row_to_dict(r) or {}
        if not _alerte_visible(d, 'comptabilite', 'paiement_tiers'):
            continue
        idb = d.get('id_bien') or ''
        type_paiement, libelle_type = _classer_depense_tiers(d)
        if type_paiement == 'paiement_syndic' and idb and idb in docs_par_bien_syndic:
            continue
        resultat.append({
            'type_paiement': type_paiement,
            'libelle_type': libelle_type,
            'id_paiement': d.get('id_depense', ''),
            'id_depense': d.get('id_depense', ''),
            'date': d.get('date_depense') or '',
            'tiers': (d.get('fournisseur') or '').strip() or '—',
            'id_tiers': '',
            'bien': (d.get('bien_adresse') or '').strip(),
            'id_bien': idb,
            'id_societe': d.get('id_societe') or '',
            'montant_centimes': _safe_int(d.get('montant')),
        })

    resultat.sort(key=lambda x: (x['date'], x['type_paiement']))
    return resultat

def ecarts_de_montant(id_societe: str = None, annee: int = None,
                       tolerance_pct: float = TOLERANCE_ECART_PCT_DEFAUT) -> list:
    """Documentation retirée de la version publique."""
    if annee is None:
        annee = _annee_courante()
    if annee < annee_plancher():
        annee = annee_plancher()
    try:
        tol = float(tolerance_pct or 0.0)
    except (TypeError, ValueError):
        tol = TOLERANCE_ECART_PCT_DEFAUT
    if tol < 0:
        tol = 0.0

    sql = """
        SELECT id_rapprochement, type_origine, id_origine,
               type_flux, id_flux, montant_centimes, statut,
               date_rapprochement, score_confiance
        FROM rapprochements
    """
    try:
        rows = fetchall(sql) or []
    except Exception:
        rows = []
    if not rows:
        return []

    regul_ids = set()
    flux_ids = set()
    depense_ids = set()
    versement_ids = set()
    document_ids = set()
    for r in rows:
        d = _row_to_dict(r) or {}
        to = d.get('type_origine') or ''
        ido = d.get('id_origine') or ''
        if not ido:
            continue
        if to == 'regularisation':
            regul_ids.add(ido)
        elif to == 'flux_loyer_attendu':
            flux_ids.add(ido)
        elif to == 'appel_fonds_syndic':
            depense_ids.add(ido)
        elif to == 'honoraires_gestionnaire':
            versement_ids.add(ido)
        elif to == 'document':
            document_ids.add(ido)

    map_origine = {}

    def _filtre_annee(a):
        return _safe_int(a) == annee

    if regul_ids:
        ph = ','.join('?' for _ in regul_ids)
        try:
            rs = fetchall(
                f"SELECT r.id_reg, r.total_decompte_syndic, r.annee, "
                f"       loc.id_bien_affecte AS id_bien, b.id_societe, "
                f"       {_mode_suivi_sql()} AS mode_suivi "
                f"FROM regularisations_charges r "
                f"LEFT JOIN locataires loc ON r.id_locataire = loc.id_locataire "
                f"LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien "
                f"LEFT JOIN societes   s   ON b.id_societe = s.id_societe "
                f"WHERE r.id_reg IN ({ph})",
                tuple(regul_ids),
            ) or []
            for x in rs:
                xd = _row_to_dict(x) or {}
                map_origine[('regularisation', xd.get('id_reg'))] = {
                    'montant': _safe_int(xd.get('total_decompte_syndic')),
                    'id_societe': xd.get('id_societe') or '',
                    'mode_suivi': xd.get('mode_suivi') or 'suivi_complet',
                    'annee': _safe_int(xd.get('annee')),
                }
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/comptabilite_alertes.py:_filtre_annee) — dette 12d", exc_info=True)
            pass

    if flux_ids:
        ph = ','.join('?' for _ in flux_ids)
        try:
            rs = fetchall(
                f"SELECT f.id_transaction, {sql_appel_propre('f')} AS appel_du_mois, f.mois_facturation, "
                f"       loc.id_locataire, loc.id_bien_affecte AS id_bien, "
                f"       b.id_societe, COALESCE(b.gestion_deleguee, 0) AS gestion_deleguee, "
                f"       {_mode_suivi_sql()} AS mode_suivi "
                f"FROM flux_financiers f "
                f"LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire "
                f"LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien "
                f"LEFT JOIN societes   s   ON b.id_societe = s.id_societe "
                f"WHERE f.id_transaction IN ({ph})",
                tuple(flux_ids),
            ) or []
            for x in rs:
                xd = _row_to_dict(x) or {}
                mf = (xd.get('mois_facturation') or '')[:4]
                map_origine[('flux_loyer_attendu', xd.get('id_transaction'))] = {
                    'montant': _safe_int(xd.get('appel_du_mois')),
                    'id_societe': xd.get('id_societe') or '',
                    'id_bien': xd.get('id_bien') or '',
                    'id_locataire': xd.get('id_locataire') or '',
                    'gestion_deleguee': _safe_int(xd.get('gestion_deleguee')),
                    'mode_suivi': xd.get('mode_suivi') or 'suivi_complet',
                    'annee': _safe_int(mf) if mf.isdigit() else 0,
                }
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/comptabilite_alertes.py:_filtre_annee) — dette 12d", exc_info=True)
            pass

    if depense_ids:
        ph = ','.join('?' for _ in depense_ids)
        try:
            rs = fetchall(
                f"SELECT d.id_depense, d.montant, d.date_depense, "
                f"       COALESCE(NULLIF(d.id_societe, ''), b.id_societe) AS id_societe, "
                f"       {_mode_suivi_sql()} AS mode_suivi "
                f"FROM depenses d "
                f"LEFT JOIN biens b ON d.id_bien = b.id_bien "
                f"LEFT JOIN societes s ON COALESCE(NULLIF(d.id_societe, ''), b.id_societe) = s.id_societe "
                f"WHERE d.id_depense IN ({ph})",
                tuple(depense_ids),
            ) or []
            for x in rs:
                xd = _row_to_dict(x) or {}
                dd = (xd.get('date_depense') or '')[:4]
                map_origine[('appel_fonds_syndic', xd.get('id_depense'))] = {
                    'montant': _safe_int(xd.get('montant')),
                    'id_societe': xd.get('id_societe') or '',
                    'mode_suivi': xd.get('mode_suivi') or 'suivi_complet',
                    'annee': _safe_int(dd) if dd.isdigit() else 0,
                }
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/comptabilite_alertes.py:_filtre_annee) — dette 12d", exc_info=True)
            pass

    if versement_ids:
        ph = ','.join('?' for _ in versement_ids)
        try:
            rs = fetchall(
                f"SELECT v.id_versement, v.honoraires_gestionnaire, v.date_versement, "
                f"       b.id_societe, {_mode_suivi_sql()} AS mode_suivi "
                f"FROM versements_gestionnaire v "
                f"LEFT JOIN biens b ON v.id_bien = b.id_bien "
                f"LEFT JOIN societes s ON b.id_societe = s.id_societe "
                f"WHERE v.id_versement IN ({ph})",
                tuple(versement_ids),
            ) or []
            for x in rs:
                xd = _row_to_dict(x) or {}
                dv = (xd.get('date_versement') or '')[:4]
                map_origine[('honoraires_gestionnaire', xd.get('id_versement'))] = {
                    'montant': _safe_int(xd.get('honoraires_gestionnaire')),
                    'id_societe': xd.get('id_societe') or '',
                    'mode_suivi': xd.get('mode_suivi') or 'suivi_complet',
                    'annee': _safe_int(dv) if dv.isdigit() else 0,
                }
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/comptabilite_alertes.py:_filtre_annee) — dette 12d", exc_info=True)
            pass

    if document_ids:
        ph = ','.join('?' for _ in document_ids)
        try:
            rs = fetchall(
                f"SELECT d.id_document, d.montant_cents, d.annee_document, "
                f"       (CASE WHEN d.type_entite='bien' THEN d.id_entite ELSE '' END) AS id_bien, "
                f"       b.id_societe, {_mode_suivi_sql()} AS mode_suivi "
                f"FROM documents d "
                f"LEFT JOIN biens b ON d.type_entite='bien' AND d.id_entite = b.id_bien "
                f"LEFT JOIN societes s ON b.id_societe = s.id_societe "
                f"WHERE d.id_document IN ({ph})",
                tuple(document_ids),
            ) or []
            for x in rs:
                xd = _row_to_dict(x) or {}
                map_origine[('document', xd.get('id_document'))] = {
                    'montant': _safe_int(xd.get('montant_cents')),
                    'id_societe': xd.get('id_societe') or '',
                    'mode_suivi': xd.get('mode_suivi') or 'suivi_complet',
                    'annee': _safe_int(xd.get('annee_document')),
                }
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/comptabilite_alertes.py:_filtre_annee) — dette 12d", exc_info=True)
            pass

    resultat = []
    for r in rows:
        d = _row_to_dict(r) or {}
        to = d.get('type_origine') or ''
        ido = d.get('id_origine') or ''
        meta = map_origine.get((to, ido))
        if not meta:
            continue
        if not _alerte_visible(meta, 'operations', 'rapprochement_bancaire'):
            continue
        if to == 'flux_loyer_attendu' and _safe_int(meta.get('gestion_deleguee')):
            continue

        if id_societe and meta.get('id_societe') and meta['id_societe'] != id_societe:
            continue
        if annee and meta.get('annee') and meta['annee'] != annee:
            continue
        attendu = _safe_int(meta.get('montant'))
        rapproche = _safe_int(d.get('montant_centimes'))
        if attendu <= 0:

            continue
        ecart = abs(attendu - rapproche)
        ecart_pct = (ecart / attendu) if attendu > 0 else 0.0
        if ecart_pct < tol:
            continue
        resultat.append({
            'id_rapprochement':           _safe_int(d.get('id_rapprochement')),
            'type_origine':               to,
            'id_origine':                 ido,
            'type_flux':                  d.get('type_flux') or '',
            'id_flux':                    d.get('id_flux') or '',
            'montant_attendu_centimes':   attendu,
            'montant_rapproche_centimes': rapproche,
            'ecart_centimes':             ecart,
            'ecart_pct':                  round(ecart_pct, 4),
            'id_societe':                 meta.get('id_societe') or '',
            'id_bien':                    meta.get('id_bien') or '',
            'id_locataire':               meta.get('id_locataire') or '',
            'score_confiance':            d.get('score_confiance'),
            'statut':                     d.get('statut') or '',
            'date_creation':              d.get('date_rapprochement') or '',
        })
    resultat.sort(key=lambda x: -x['ecart_pct'])
    return resultat

def compteurs_alertes(id_societe: str = None, annee: int = None) -> dict:
    """Documentation retirée de la version publique."""
    c1 = len(loyers_non_encaisses(id_societe=id_societe, annee=annee))
    c2 = len(flux_non_rapproches(id_societe=id_societe, annee=annee))
    c3 = len(regul_sans_justificatif(id_societe=id_societe, annee=annee))
    c4 = len(paiements_tiers_sans_document(id_societe=id_societe, annee=annee))
    c5 = len(ecarts_de_montant(id_societe=id_societe, annee=annee))
    return {
        'loyers_non_encaisses':          c1,
        'flux_non_rapproches':           c2,
        'regul_sans_justificatif':       c3,
        'paiements_tiers_sans_document': c4,
        'ecarts_de_montant':             c5,
        'total':                         c1 + c2 + c3 + c4 + c5,
    }
