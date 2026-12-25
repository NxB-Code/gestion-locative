"""Documentation retirée de la version publique."""
from __future__ import annotations

from db.core import fetchall, fetchone
from db.fiscal.tva_echeance import TvaIllisible, tva_du_flux
from db.frais_avances import frais_payes_de_la_periode
from db.plancher import annee_plancher
from db.regularisation_paiements import paiements_de_la_periode, recus_et_rendus
from db.ventilation_loyers import appel_affiche_flux, remise_flux, sql_tva_figee
from services.comptabilite_categorisation import (
    deduire_categorie_flux,
    deduire_categorie_depense,
    CODE_LOYER_ENCAISSE,
    CODE_PROVISION_CHARGES,
)

def _ventiler_encaissement(loyer_hc, charges, encaisse):
    """Documentation retirée de la version publique."""
    appels_propres = loyer_hc + charges
    if appels_propres > 0 and encaisse != 0:
        part_loyer = (encaisse * loyer_hc) // appels_propres
        return part_loyer, encaisse - part_loyer
    return encaisse, 0

def _row_to_dict(row):
    """Documentation retirée de la version publique."""
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    try:
        return dict(row)
    except Exception:
        return row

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

def parts_encaissees_des_flux(flux_rows, conn=None) -> dict:
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import charger_paiements, paiements_datees_du_flux, ventiler_flux_par_date
    flux = [dict(r) for r in flux_rows]
    banque, details = charger_paiements([fx['id_transaction'] for fx in flux], conn=conn)
    parts = {}
    for fx in flux:
        _source, par_date, _motif = paiements_datees_du_flux(fx, banque, details)
        if not par_date:
            parts[fx['id_transaction']] = (_safe_int(fx.get('total_encaisse_reel')), 0, 0)
            continue
        ventiles = ventiler_flux_par_date(fx, par_date).values()
        loyer = sum(part for part, _prov in ventiles)
        provisions = sum(prov for _part, prov in ventiles)
        parts[fx['id_transaction']] = (loyer, provisions, sum(par_date.values()) - loyer - provisions)
    return parts

def tva_attendue_du_flux(flux) -> int:
    """Documentation retirée de la version publique."""
    try:
        return tva_du_flux(flux).tva_en_sus
    except TvaIllisible as erreur:
        erreur.id_transaction = flux.get('id_transaction')
        raise

def _libelle_bien(bien_row) -> str:
    """Documentation retirée de la version publique."""
    if not bien_row:
        return ''
    bd = _row_to_dict(bien_row) or {}
    adr = (bd.get('adresse_complete') or '').strip()
    if adr:
        return adr
    return bd.get('id_bien', '') or ''

def _section_a_regularisations(id_societe: str, annee: int, id_bien: str = None) -> list:
    """Documentation retirée de la version publique."""
    sql = """
        SELECT r.id_reg, r.annee, r.id_locataire,
               r.charges_appelees, r.charges_reelles, r.ecart,
               r.statut, r.statut_rapprochement,
               r.total_decompte_syndic,
               r.id_syndic, r.id_gestionnaire,
               r.date_envoi_decompte, r.notes,
               loc.identite_complete AS locataire_nom,
               loc.id_bien_affecte   AS id_bien,
               b.adresse_complete    AS bien_adresse,
               b.id_societe          AS id_societe_bien,
               syn.nom AS syndic_nom,
               ges.nom AS gestionnaire_nom
        FROM regularisations_charges r
        LEFT JOIN locataires    loc ON r.id_locataire = loc.id_locataire
        LEFT JOIN biens         b   ON loc.id_bien_affecte = b.id_bien
        LEFT JOIN syndics       syn ON r.id_syndic = syn.id_syndic
        LEFT JOIN gestionnaires ges ON r.id_gestionnaire = ges.id_gestionnaire
        WHERE b.id_societe = ?
          AND r.annee >= ?
          AND r.annee = ?
          AND (r.archive = 0 OR r.archive IS NULL)
    """
    params = [id_societe, annee_plancher(), annee]
    if id_bien:
        sql += " AND loc.id_bien_affecte = ?"
        params.append(id_bien)
    sql += " ORDER BY r.annee DESC, b.adresse_complete"

    try:
        rows = fetchall(sql, tuple(params)) or []
    except Exception:
        rows = []

    resultat = []
    for r in rows:
        d = _row_to_dict(r) or {}
        id_reg = d.get('id_reg', '')
        resultat.append({
            'id_reg': id_reg,
            'bien': {
                'id_bien': d.get('id_bien', '') or '',
                'libelle': (d.get('bien_adresse') or '').strip() or (d.get('id_bien') or ''),
            },
            'locataire': {
                'id_locataire': d.get('id_locataire', '') or '',
                'nom':          (d.get('locataire_nom') or '').strip(),
            },
            'syndic': {
                'id_syndic': d.get('id_syndic', '') or '',
                'nom':       (d.get('syndic_nom') or '').strip(),
            },
            'gestionnaire': {
                'id_gestionnaire': d.get('id_gestionnaire', '') or '',
                'nom':             (d.get('gestionnaire_nom') or '').strip(),
            },
            'total_decompte_syndic': _safe_int(d.get('total_decompte_syndic')),
            'charges_appelees':      _safe_int(d.get('charges_appelees')),
            'charges_reelles':       _safe_int(d.get('charges_reelles')),
            'ecart':                 _safe_int(d.get('ecart')),
            'statut_rapprochement':  d.get('statut_rapprochement') or 'non_rapproche',
            'statut':                d.get('statut') or '',
            'lien_rapprochement':    f"/regularisations/{id_reg}/rapprochement",
            'documents_lies':        [],
        })
    return resultat

def _section_b_revenus_locatifs(id_societe: str, annee: int, id_bien: str = None) -> dict:
    """Documentation retirée de la version publique."""
    annee_str = f"{annee:04d}"
    sql = f"""
        SELECT f.id_transaction, f.mois_facturation, f.date_encaissement,
               f.loyer_hc_appele, f.charges_appelees, f.remise_base, f.remise_taxe,
               f.total_appele, f.total_encaisse_reel, {sql_tva_figee('f')},
               f.code_categorie, f.type_document, f.statut_paiement,
               f.numero_quittance, f.notes_paiement,
               loc.id_bien_affecte AS id_bien,
               b.adresse_complete AS bien_adresse,
               b.id_societe        AS id_societe_bien
        FROM flux_financiers f
        LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
        LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien
        WHERE b.id_societe = ?
          AND substr(f.mois_facturation, 1, 4) = ?
          AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) >= ?
          AND (f.archive = 0 OR f.archive IS NULL)
    """
    params = [id_societe, annee_str, annee_plancher()]
    if id_bien:
        sql += " AND loc.id_bien_affecte = ?"
        params.append(id_bien)

    try:
        rows = fetchall(sql, tuple(params)) or []
    except Exception:
        rows = []

    loyers_attendus = 0
    loyers_encaisses = 0
    provisions_attendues = 0
    provisions_encaissees = 0
    tva_attendue_totale = 0
    tva_encaissee_totale = 0
    detail_par_bien_dict = {}
    flux_concernes = []
    rows = [_row_to_dict(r) or {} for r in rows]
    encaisses = parts_encaissees_des_flux(rows)

    for d in rows:
        flux_concernes.append(d.get('id_transaction', ''))
        loyer_hc = _safe_int(d.get('loyer_hc_appele'))
        charges  = _safe_int(d.get('charges_appelees'))

        part_loyer, part_charges, part_tva = encaisses[d.get('id_transaction')]
        loyer_attendu, prov_attendue = _ventiler_encaissement(
            loyer_hc, charges, loyer_hc + charges - remise_flux(d))
        tva_attendue = tva_attendue_du_flux(d)

        loyers_attendus      += loyer_attendu
        provisions_attendues += prov_attendue
        loyers_encaisses     += part_loyer
        provisions_encaissees += part_charges
        tva_attendue_totale  += tva_attendue
        tva_encaissee_totale += part_tva

        idb = d.get('id_bien', '') or ''
        if idb not in detail_par_bien_dict:
            detail_par_bien_dict[idb] = {
                'id_bien': idb,
                'libelle': (d.get('bien_adresse') or '').strip() or idb,
                'loyers_attendus':      0,
                'loyers_encaisses':     0,
                'provisions_attendues': 0,
                'provisions_encaissees': 0,
                'tva_attendue':         0,
                'tva_encaissee':        0,
                'ecart_tva':            0,

                'premier_flux_id':      d.get('id_transaction', '') or '',
            }
        ddb = detail_par_bien_dict[idb]
        ddb['loyers_attendus']      += loyer_attendu
        ddb['loyers_encaisses']     += part_loyer
        ddb['provisions_attendues'] += prov_attendue
        ddb['provisions_encaissees'] += part_charges
        ddb['tva_attendue']         += tva_attendue
        ddb['tva_encaissee']        += part_tva
        ddb['ecart_tva']             = ddb['tva_encaissee'] - ddb['tva_attendue']

        if not ddb.get('premier_flux_id') and d.get('id_transaction'):
            ddb['premier_flux_id'] = d.get('id_transaction', '')

    return {
        'loyers_attendus_centimes':   loyers_attendus,
        'loyers_encaisses_centimes':  loyers_encaisses,
        'provisions_attendues':       provisions_attendues,
        'provisions_encaissees':      provisions_encaissees,
        'ecart_loyer':                loyers_encaisses - loyers_attendus,
        'ecart_provisions':           provisions_encaissees - provisions_attendues,
        'tva_attendue':               tva_attendue_totale,
        'tva_encaissee':              tva_encaissee_totale,
        'ecart_tva':                  tva_encaissee_totale - tva_attendue_totale,
        'detail_par_bien':            list(detail_par_bien_dict.values()),
        'flux_concernes':             flux_concernes,
    }

def _section_c_depenses_par_categorie(id_societe: str, annee: int, id_bien: str = None) -> list:
    """Documentation retirée de la version publique."""
    annee_str = f"{annee:04d}"

    sql = """
        SELECT d.id_depense, d.date_depense, d.categorie, d.sous_categorie,
               d.libelle, d.montant, d.id_bien, d.recuperable,
               d.fournisseur, d.reference, d.notes,
               b.adresse_complete AS bien_adresse
        FROM depenses d
        LEFT JOIN biens b ON d.id_bien = b.id_bien
        WHERE d.id_societe = ?
          AND substr(d.date_depense, 1, 4) = ?
          AND CAST(substr(d.date_depense, 1, 4) AS INTEGER) >= ?
          AND (d.archive = 0 OR d.archive IS NULL)
    """
    params = [id_societe, annee_str, annee_plancher()]
    if id_bien:
        sql += " AND d.id_bien = ?"
        params.append(id_bien)

    try:
        rows = fetchall(sql, tuple(params)) or []
    except Exception:
        rows = []

    agreg = {}
    for r in rows:
        d = _row_to_dict(r) or {}
        code = deduire_categorie_depense(d) or 'AUTRE_NON_RECUP'
        if code not in agreg:
            agreg[code] = {
                'code_categorie':  code,
                'libelle':         '',
                'total_centimes':  0,
                'recuperable':     0,
                'nb_lignes':       0,
                'ids_depenses':    [],
                'ordre_affichage': 999,
                'lignes':          [],
                'libelles_legacy': [],
            }
        montant = _safe_int(d.get('montant'))
        agreg[code]['total_centimes'] += montant
        agreg[code]['nb_lignes']      += 1
        agreg[code]['ids_depenses'].append(d.get('id_depense', ''))

        recup = _safe_int(d.get('recuperable'))
        if recup == 1:
            agreg[code]['recuperable'] = 1

        agreg[code]['lignes'].append({
            'id_depense':     d.get('id_depense', '') or '',
            'date_depense':   d.get('date_depense', '') or '',
            'libelle':        (d.get('libelle') or '').strip(),
            'fournisseur':    (d.get('fournisseur') or '').strip(),
            'id_bien':        d.get('id_bien', '') or '',
            'libelle_bien':   (d.get('bien_adresse') or '').strip() or (d.get('id_bien') or ''),
            'sous_categorie': (d.get('sous_categorie') or '').strip(),
            'recuperable':    recup,
            'montant_centimes': montant,
        })

        leg = (d.get('categorie') or '').strip()
        if leg and leg not in agreg[code]['libelles_legacy']:
            agreg[code]['libelles_legacy'].append(leg)

    for ligne in agreg.values():
        ligne['lignes'].sort(key=lambda x: x.get('date_depense', ''), reverse=True)

    if agreg:
        try:
            cat_rows = fetchall(
                "SELECT code, libelle, ordre_affichage, recuperable_default "
                "FROM categories_comptables"
            ) or []
            cat_map = {_row_to_dict(c)['code']: _row_to_dict(c) for c in cat_rows}
            for code, ligne in agreg.items():
                meta = cat_map.get(code)
                if meta:
                    ligne['libelle']         = meta.get('libelle') or code
                    ligne['ordre_affichage'] = _safe_int(meta.get('ordre_affichage')) or 999
                else:
                    ligne['libelle'] = code
        except Exception:
            for code, ligne in agreg.items():
                if not ligne['libelle']:
                    ligne['libelle'] = code

    return sorted(agreg.values(), key=lambda x: (x.get('ordre_affichage', 999), x.get('code_categorie', '')))

def _section_d_paiements_tiers(id_societe: str, annee: int, id_bien: str = None) -> dict:
    """Documentation retirée de la version publique."""
    annee_str = f"{annee:04d}"

    sql_gest = """
        SELECT g.id_gestionnaire, g.nom,
               b.id_bien, b.adresse_complete
        FROM bien_gestionnaires bg
        JOIN biens          b ON bg.id_bien = b.id_bien
        JOIN gestionnaires  g ON bg.id_gestionnaire = g.id_gestionnaire
        WHERE b.id_societe = ?
          AND (bg.date_fin_mandat IS NULL OR bg.date_fin_mandat = '' OR bg.date_fin_mandat >= ?)
          AND (b.archive = 0 OR b.archive IS NULL)
    """
    params_gest = [id_societe, f"{annee}-01-01"]
    if id_bien:
        sql_gest += " AND b.id_bien = ?"
        params_gest.append(id_bien)
    try:
        gest_rows = fetchall(sql_gest, tuple(params_gest)) or []
    except Exception:
        gest_rows = []

    gest_dict = {}
    for r in gest_rows:
        d = _row_to_dict(r) or {}
        gid = d.get('id_gestionnaire', '') or ''
        if gid not in gest_dict:
            gest_dict[gid] = {
                'id_gestionnaire':           gid,
                'nom':                       (d.get('nom') or '').strip(),
                'honoraires_centimes':       0,
                'versements_recus_centimes': 0,
                'biens':                     [],
                'documents':                 [],

                'lignes_versements':         [],
            }
        gest_dict[gid]['biens'].append(d.get('id_bien') or '')

    sql_vers = """
        SELECT v.id_versement, v.id_bien, v.id_gestionnaire,
               v.honoraires_gestionnaire, v.montant_net_recu,
               v.gestionnaire_nom, v.date_versement,
               v.periode_debut, v.periode_fin,
               b.adresse_complete AS bien_adresse
        FROM versements_gestionnaire v
        JOIN biens b ON v.id_bien = b.id_bien
        WHERE b.id_societe = ?
          AND substr(v.date_versement, 1, 4) = ?
          AND CAST(substr(v.date_versement, 1, 4) AS INTEGER) >= ?
    """
    params_vers = [id_societe, annee_str, annee_plancher()]
    if id_bien:
        sql_vers += " AND v.id_bien = ?"
        params_vers.append(id_bien)
    try:
        vers_rows = fetchall(sql_vers, tuple(params_vers)) or []
    except Exception:
        vers_rows = []

    for r in vers_rows:
        d = _row_to_dict(r) or {}
        idb = d.get('id_bien', '') or ''

        gid_match = None
        for gid, ginfo in gest_dict.items():
            if idb in ginfo.get('biens', []):
                gid_match = gid
                break
        if not gid_match:

            id_gest = (d.get('id_gestionnaire') or '').strip()
            nom_v = (d.get('gestionnaire_nom') or '').strip() or 'Gestionnaire inconnu'
            gid_match = f'hors_mandat::{id_gest}' if id_gest else f'hors_mandat::{nom_v}'
            if gid_match not in gest_dict:
                gest_dict[gid_match] = {
                    'id_gestionnaire':           id_gest,
                    'nom':                       f'{nom_v} (mandat clos ou bien archivé)',
                    'honoraires_centimes':       0,
                    'versements_recus_centimes': 0,
                    'biens':                     [],
                    'documents':                 [],
                    'lignes_versements':         [],
                }
        honoraires_l = _safe_int(d.get('honoraires_gestionnaire'))
        net_recu_l   = _safe_int(d.get('montant_net_recu'))
        gest_dict[gid_match]['honoraires_centimes']       += honoraires_l
        gest_dict[gid_match]['versements_recus_centimes'] += net_recu_l

        if not gest_dict[gid_match].get('premier_id_versement'):
            gest_dict[gid_match]['premier_id_versement'] = d.get('id_versement', '') or ''

        gest_dict[gid_match]['lignes_versements'].append({
            'id_versement':           d.get('id_versement', '') or '',
            'date_versement':         d.get('date_versement', '') or '',
            'periode_debut':          d.get('periode_debut', '') or '',
            'periode_fin':            d.get('periode_fin', '') or '',
            'id_bien':                idb,
            'libelle_bien':           (d.get('bien_adresse') or '').strip() or idb,
            'honoraires_centimes':    honoraires_l,
            'montant_net_recu_centimes': net_recu_l,
        })

    for ginfo in gest_dict.values():
        ginfo['lignes_versements'].sort(key=lambda x: x.get('date_versement', ''), reverse=True)

    gestionnaires = list(gest_dict.values())

    sql_syn = """
        SELECT s.id_syndic, s.nom,
               b.id_bien, b.adresse_complete
        FROM bien_syndics bs
        JOIN biens   b ON bs.id_bien = b.id_bien
        JOIN syndics s ON bs.id_syndic = s.id_syndic
        WHERE b.id_societe = ?
          AND (bs.date_fin IS NULL OR bs.date_fin = '' OR bs.date_fin >= ?)
          AND (b.archive = 0 OR b.archive IS NULL)
    """
    params_syn = [id_societe, f"{annee}-01-01"]
    if id_bien:
        sql_syn += " AND b.id_bien = ?"
        params_syn.append(id_bien)
    try:
        syn_rows = fetchall(sql_syn, tuple(params_syn)) or []
    except Exception:
        syn_rows = []

    syn_dict = {}
    for r in syn_rows:
        d = _row_to_dict(r) or {}
        sid = d.get('id_syndic', '') or ''
        if sid not in syn_dict:
            syn_dict[sid] = {
                'id_syndic':                    sid,
                'nom':                          (d.get('nom') or '').strip(),
                'appels_de_fonds_centimes':     0,
                'paiements_effectues_centimes': 0,
                'ecart':                        0,
                'biens':                        [],

                'lignes_paiements':             [],
            }
        syn_dict[sid]['biens'].append(d.get('id_bien') or '')

    sql_af = """
        SELECT d.id_depense, d.id_bien, d.montant, d.date_depense, d.notes,
               d.libelle, d.fournisseur, d.rapproche,
               b.adresse_complete AS bien_adresse
        FROM depenses d
        LEFT JOIN biens b ON d.id_bien = b.id_bien
        WHERE d.id_societe = ?
          AND substr(d.date_depense, 1, 4) = ?
          AND CAST(substr(d.date_depense, 1, 4) AS INTEGER) >= ?
          AND (d.categorie = 'Charges de copropriete' OR d.categorie = 'Charges de copropriété')
          AND (d.archive = 0 OR d.archive IS NULL)
    """
    params_af = [id_societe, annee_str, annee_plancher()]
    if id_bien:
        sql_af += " AND d.id_bien = ?"
        params_af.append(id_bien)
    try:
        af_rows = fetchall(sql_af, tuple(params_af)) or []
    except Exception:
        af_rows = []

    ids_depenses_af_validees = set()
    try:
        rows_af_valides = fetchall(
            "SELECT DISTINCT id_origine FROM rapprochements "
            "WHERE type_origine = 'appel_fonds_syndic' "
            "  AND statut IN ('rapproche_total', 'rapproche_partiel')"
        ) or []
        for r_af in rows_af_valides:
            rd_af = _row_to_dict(r_af) or {}
            if rd_af.get('id_origine'):
                ids_depenses_af_validees.add(rd_af['id_origine'])
    except Exception:
        ids_depenses_af_validees = set()

    for r in af_rows:
        d = _row_to_dict(r) or {}
        idb = d.get('id_bien', '') or ''
        sid_match = None
        for sid, sinfo in syn_dict.items():
            if idb in sinfo.get('biens', []):
                sid_match = sid
                break
        if sid_match:
            montant = _safe_int(d.get('montant'))
            syn_dict[sid_match]['appels_de_fonds_centimes'] += montant

            id_dep = d.get('id_depense', '') or ''
            if _safe_int(d.get('rapproche')) or id_dep in ids_depenses_af_validees:
                syn_dict[sid_match]['paiements_effectues_centimes'] += montant

            if not syn_dict[sid_match].get('premier_id_depense_af'):
                syn_dict[sid_match]['premier_id_depense_af'] = d.get('id_depense', '') or ''

            syn_dict[sid_match]['lignes_paiements'].append({
                'id_depense':       d.get('id_depense', '') or '',
                'date_depense':     d.get('date_depense', '') or '',
                'libelle':          (d.get('libelle') or '').strip(),
                'fournisseur':      (d.get('fournisseur') or '').strip(),
                'id_bien':          idb,
                'libelle_bien':     (d.get('bien_adresse') or '').strip() or idb,
                'montant_centimes': montant,
            })

    for sinfo in syn_dict.values():
        sinfo['lignes_paiements'].sort(key=lambda x: x.get('date_depense', ''), reverse=True)

    for sinfo in syn_dict.values():
        sinfo['ecart'] = sinfo['appels_de_fonds_centimes'] - sinfo['paiements_effectues_centimes']

    syndics = list(syn_dict.values())

    return {
        'gestionnaires': gestionnaires,
        'syndics':       syndics,
    }

def _avec_regularisations(solde: dict, paiements: list) -> dict:
    """Documentation retirée de la version publique."""
    if not paiements:
        return solde
    recus, rendus = recus_et_rendus(paiements)
    return dict(solde,
                total_entrant_centimes=solde['total_entrant_centimes'] + recus,
                total_sortant_centimes=solde['total_sortant_centimes'] + rendus,
                solde_centimes=solde['solde_centimes'] + recus - rendus,
                regularisations_recues_centimes=recus, regularisations_rendues_centimes=rendus)

def _regularisations_payees(annee: int, id_societe: str = None, id_bien: str = None) -> list:
    """Documentation retirée de la version publique."""
    return paiements_de_la_periode(f"{annee:04d}-01-01", f"{annee:04d}-12-31", id_societe, id_bien)

def _avec_frais_rembourses(solde: dict, frais: list) -> dict:
    """Documentation retirée de la version publique."""
    if not frais:
        return solde
    total = sum(f['montant'] for f in frais)
    return dict(solde,
                total_entrant_centimes=solde['total_entrant_centimes'] + total,
                solde_centimes=solde['solde_centimes'] + total,
                frais_rembourses_centimes=total)

def _frais_rembourses(annee: int, id_societe: str = None, id_bien: str = None) -> list:
    """Documentation retirée de la version publique."""
    return frais_payes_de_la_periode(f"{annee:04d}-01-01", f"{annee:04d}-12-31", id_societe, id_bien)

def _section_e_solde(section_b: dict, section_c: list, id_societe: str, annee: int, id_bien: str = None,
                     paiements: list = (), frais: list = ()) -> dict:
    """Documentation retirée de la version publique."""

    total_entrant_entite = (
        _safe_int(section_b.get('loyers_encaisses_centimes')) +
        _safe_int(section_b.get('provisions_encaissees')) +
        _safe_int(section_b.get('tva_encaissee'))
    )

    total_sortant_entite = sum(_safe_int(c.get('total_centimes')) for c in (section_c or []))

    detail_par_categorie = []
    for c in section_c or []:
        detail_par_categorie.append({
            'code_categorie': c.get('code_categorie', ''),
            'libelle':        c.get('libelle', ''),
            'total_centimes': _safe_int(c.get('total_centimes')),
        })

    biens_dict = {}
    for det in section_b.get('detail_par_bien', []) or []:
        idb = det.get('id_bien', '') or ''
        biens_dict[idb] = {
            'id_bien':           idb,
            'libelle':           det.get('libelle', '') or idb,
            'entrant_centimes':  (_safe_int(det.get('loyers_encaisses')) + _safe_int(det.get('provisions_encaissees'))
                                  + _safe_int(det.get('tva_encaissee'))),
            'sortant_centimes':  0,
            'solde_centimes':    0,
        }

    annee_str = f"{annee:04d}"
    sql_dep_bien = """
        SELECT d.id_bien, b.adresse_complete, COALESCE(SUM(d.montant), 0) AS total
        FROM depenses d
        LEFT JOIN biens b ON d.id_bien = b.id_bien
        WHERE d.id_societe = ?
          AND substr(d.date_depense, 1, 4) = ?
          AND CAST(substr(d.date_depense, 1, 4) AS INTEGER) >= ?
          AND (d.archive = 0 OR d.archive IS NULL)
        GROUP BY d.id_bien
    """
    params = [id_societe, annee_str, annee_plancher()]
    if id_bien:
        sql_dep_bien += " HAVING d.id_bien = ?"
        params.append(id_bien)

    try:
        rows = fetchall(sql_dep_bien, tuple(params)) or []
    except Exception:
        rows = []

    for r in rows:
        d = _row_to_dict(r) or {}
        idb = d.get('id_bien', '') or ''
        if idb not in biens_dict:
            biens_dict[idb] = {
                'id_bien':          idb,
                'libelle':          (d.get('adresse_complete') or '').strip() or idb,
                'entrant_centimes': 0,
                'sortant_centimes': 0,
                'solde_centimes':   0,
            }
        biens_dict[idb]['sortant_centimes'] += _safe_int(d.get('total'))

    for p in paiements:
        info = biens_dict.setdefault(p['id_bien'], {
            'id_bien': p['id_bien'], 'libelle': (p['bien'] or '').strip() or p['id_bien'],
            'entrant_centimes': 0, 'sortant_centimes': 0, 'solde_centimes': 0})
        info['entrant_centimes' if p['sens'] == 'recu' else 'sortant_centimes'] += p['montant']
    for f in frais:
        info = biens_dict.setdefault(f['id_bien'], {
            'id_bien': f['id_bien'], 'libelle': (f['bien'] or '').strip() or f['id_bien'],
            'entrant_centimes': 0, 'sortant_centimes': 0, 'solde_centimes': 0})
        info['entrant_centimes'] += f['montant']

    for idb, info in biens_dict.items():
        info['solde_centimes'] = info['entrant_centimes'] - info['sortant_centimes']

    return {
        'entite': _avec_frais_rembourses(_avec_regularisations({
            'total_entrant_centimes': total_entrant_entite,
            'total_sortant_centimes': total_sortant_entite,
            'solde_centimes':         total_entrant_entite - total_sortant_entite,
            'detail_par_categorie':   detail_par_categorie,
        }, paiements), frais),
        'biens': sorted(biens_dict.values(), key=lambda x: x.get('libelle', '')),
    }

def synthese_entite(id_societe: str, annee: int, id_bien: str = None) -> dict:
    """Documentation retirée de la version publique."""

    if annee < annee_plancher():
        annee = annee_plancher()

    section_a = _section_a_regularisations(id_societe, annee, id_bien)
    section_b = _section_b_revenus_locatifs(id_societe, annee, id_bien)
    section_c = _section_c_depenses_par_categorie(id_societe, annee, id_bien)
    section_d = _section_d_paiements_tiers(id_societe, annee, id_bien)
    section_e = _section_e_solde(section_b, section_c, id_societe, annee, id_bien,
                                 _regularisations_payees(annee, id_societe, id_bien),
                                 _frais_rembourses(annee, id_societe, id_bien))

    return {
        'filtre': {
            'id_societe': id_societe,
            'annee':      annee,
            'id_bien':    id_bien or '',
        },
        'A_regularisations':       section_a,
        'B_revenus_locatifs':      section_b,
        'C_depenses_par_categorie': section_c,
        'D_paiements_tiers':       section_d,
        'E_solde':                 section_e,
    }

def dashboard_global(annee: int) -> dict:
    """Documentation retirée de la version publique."""
    if annee is None or annee < annee_plancher():
        annee = annee_plancher()

    try:
        rows_soc = fetchall(
            "SELECT id_societe, nom_societe, forme_juridique "
            "FROM societes "
            "WHERE (archive = 0 OR archive IS NULL) "
            "ORDER BY nom_societe"
        ) or []
    except Exception:
        rows_soc = []

    entites = []
    total_revenus = 0
    total_depenses = 0
    for s in rows_soc:
        sd = _row_to_dict(s) or {}
        ids = sd.get('id_societe') or ''
        if not ids:
            continue
        try:
            synth = synthese_entite(ids, annee, None)
        except TvaIllisible:
            raise
        except Exception:
            synth = None
        revenus = 0
        depenses = 0
        if synth:
            revenus = _safe_int((synth.get('E_solde') or {}).get('entite', {}).get('total_entrant_centimes'))
            depenses = _safe_int((synth.get('E_solde') or {}).get('entite', {}).get('total_sortant_centimes'))

        try:
            row_b = fetchone(
                "SELECT COUNT(*) AS n FROM biens "
                "WHERE id_societe = ? AND (archive = 0 OR archive IS NULL)",
                (ids,),
            )
            nb_biens = _safe_int((_row_to_dict(row_b) or {}).get('n'))
        except Exception:
            nb_biens = 0

        try:
            row_bx = fetchone(
                "SELECT COUNT(*) AS n FROM baux bx "
                "JOIN locataires loc ON bx.id_locataire = loc.id_locataire "
                "JOIN biens      b   ON loc.id_bien_affecte = b.id_bien "
                "WHERE b.id_societe = ? "
                "  AND (bx.statut = 'En cours' OR bx.statut = 'Actif')",
                (ids,),
            )
            nb_baux = _safe_int((_row_to_dict(row_bx) or {}).get('n'))
        except Exception:
            nb_baux = 0

        entites.append({
            'id_societe':              ids,
            'nom':                     (sd.get('nom_societe') or '').strip(),
            'forme':                   (sd.get('forme_juridique') or '').strip(),
            'total_revenus_centimes':  revenus,
            'total_depenses_centimes': depenses,
            'solde_centimes':          revenus - depenses,
            'nb_biens':                nb_biens,
            'nb_baux_actifs':          nb_baux,
        })
        total_revenus += revenus
        total_depenses += depenses

    nb_regul_a_rapp = 0
    nb_flux_non_rapp = 0
    nb_alertes_total = 0
    try:

        row_reg = fetchone(
            "SELECT COUNT(*) AS n FROM regularisations_charges "
            "WHERE annee >= ? AND annee = ? "
            "  AND (archive = 0 OR archive IS NULL) "
            "  AND statut_rapprochement IN ('non_rapproche','rapprochement_propose','rapproche_partiel','ecart_a_verifier')",
            (annee_plancher(), annee),
        )
        nb_regul_a_rapp = _safe_int((_row_to_dict(row_reg) or {}).get('n'))
    except Exception:
        nb_regul_a_rapp = 0

    try:
        from services.comptabilite_alertes import compteurs_alertes, flux_non_rapproches
        comp = compteurs_alertes(id_societe=None, annee=annee) or {}
        nb_flux_non_rapp = _safe_int(comp.get('flux_non_rapproches'))
        nb_alertes_total = _safe_int(comp.get('total'))
    except Exception:
        nb_flux_non_rapp = 0
        nb_alertes_total = 0

    return {
        'annee': annee,
        'entites': entites,
        'totaux': {
            'total_revenus_centimes':  total_revenus,
            'total_depenses_centimes': total_depenses,
            'solde_centimes':          total_revenus - total_depenses,
        },
        'indicateurs_globaux': {
            'nb_regul_a_rapprocher':  nb_regul_a_rapp,
            'nb_flux_non_rapproches': nb_flux_non_rapp,
            'nb_alertes_total':       nb_alertes_total,
        },
    }

def _bien_metadata(id_bien: str) -> dict:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return None
    try:
        row = fetchone(
            "SELECT id_bien, id_societe, adresse_complete, type_lot, surface_m2 "
            "FROM biens WHERE id_bien = ?",
            (id_bien,),
        )
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/comptabilite_controle.py:_bien_metadata) — dette 12d", exc_info=True)
        return None
    if not row:
        return None
    d = _row_to_dict(row) or {}
    return {
        'id_bien':    d.get('id_bien', '') or '',
        'libelle':    (d.get('adresse_complete') or '').strip() or (d.get('id_bien') or ''),
        'adresse':    (d.get('adresse_complete') or '').strip(),
        'type_lot':   (d.get('type_lot') or '').strip(),
        'surface_m2': d.get('surface_m2'),
        'id_societe': d.get('id_societe', '') or '',
    }

def _societe_metadata(id_societe: str) -> dict:
    """Documentation retirée de la version publique."""
    if not id_societe:
        return None
    try:
        row = fetchone(
            "SELECT id_societe, nom_societe, forme_juridique "
            "FROM societes WHERE id_societe = ?",
            (id_societe,),
        )
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/comptabilite_controle.py:_societe_metadata) — dette 12d", exc_info=True)
        return None
    if not row:
        return None
    d = _row_to_dict(row) or {}
    return {
        'id_societe':      d.get('id_societe', '') or '',
        'nom':             (d.get('nom_societe') or '').strip(),
        'forme_juridique': (d.get('forme_juridique') or '').strip(),
    }

def _locataire_actif_pour_bien(id_bien: str, annee: int) -> dict:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return None
    fin_annee = f"{annee}-12-31"
    debut_annee = f"{annee}-01-01"
    try:

        from db.gestion import analyser_fin_bail  # noqa: PLC0415
        candidats = fetchall(
            """
            SELECT * FROM locataires
            WHERE id_bien_affecte = ?
              AND (archive = 0 OR archive IS NULL)
              AND (date_entree_bail IS NULL OR date_entree_bail = '' OR date_entree_bail <= ?)
            ORDER BY date_entree_bail DESC
            """,
            (id_bien, fin_annee),
        ) or []
        row = None
        for candidat in candidats:
            fin = analyser_fin_bail(dict(candidat), avec_points=False)['fin']
            if not fin or fin >= debut_annee:
                row = candidat
                break
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (services/comptabilite_controle.py:_locataire_actif_pour_bien) — dette 12d", exc_info=True)
        return None
    if not row:
        return None
    d = _row_to_dict(row) or {}
    statut = (d.get('statut_locataire') or '').strip()
    return {
        'id_locataire': d.get('id_locataire', '') or '',
        'nom':          (d.get('identite_complete') or '').strip(),
        'date_entree':  d.get('date_entree_bail', '') or '',
        'date_sortie':  d.get('date_expiration_bail', '') or '',
        'statut':       statut,
        'present':      statut.lower() in ('actif', 'en cours', 'present'),
    }

def _section_a_revenus_bien(id_bien: str, annee: int) -> dict:
    """Documentation retirée de la version publique."""
    annee_str = f"{annee:04d}"

    try:
        rows = fetchall(
            f"""
            SELECT f.id_transaction, f.mois_facturation, f.id_locataire,
                   f.loyer_hc_appele, f.charges_appelees, f.remise_base, f.remise_taxe,
                   f.total_appele, f.total_encaisse_reel, {sql_tva_figee('f')},
                   f.code_categorie, f.type_document, f.statut_paiement,
                   f.numero_quittance, f.notes_paiement, f.date_encaissement,
                   loc.identite_complete AS locataire_nom
            FROM flux_financiers f
            LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
            WHERE loc.id_bien_affecte = ?
              AND substr(f.mois_facturation, 1, 4) = ?
              AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) >= ?
              AND (f.archive = 0 OR f.archive IS NULL)
            ORDER BY f.mois_facturation
            """,
            (id_bien, annee_str, annee_plancher()),
        ) or []
    except Exception:
        rows = []

    loyers_attendus = 0
    loyers_encaisses = 0
    provisions_attendues = 0
    provisions_encaissees = 0
    tva_attendue_totale = 0
    tva_encaissee_totale = 0
    flux_lignes = []
    rows = [_row_to_dict(r) or {} for r in rows]
    encaisses = parts_encaissees_des_flux(rows)

    for d in rows:
        loyer_hc = _safe_int(d.get('loyer_hc_appele'))
        charges  = _safe_int(d.get('charges_appelees'))
        encaisse = _safe_int(d.get('total_encaisse_reel'))
        total_appele = _safe_int(d.get('total_appele'))

        part_loyer, part_charges, part_tva = encaisses[d.get('id_transaction')]
        loyer_attendu, prov_attendue = _ventiler_encaissement(
            loyer_hc, charges, loyer_hc + charges - remise_flux(d))
        tva_attendue = tva_attendue_du_flux(d)

        loyers_attendus      += loyer_attendu
        provisions_attendues += prov_attendue
        loyers_encaisses     += part_loyer
        provisions_encaissees += part_charges
        tva_attendue_totale  += tva_attendue
        tva_encaissee_totale += part_tva

        flux_lignes.append({
            'tva_attendue':           tva_attendue,
            'id_transaction':         d.get('id_transaction', '') or '',
            'mois_facturation':       d.get('mois_facturation', '') or '',
            'date_paiement_reel':     d.get('date_encaissement', '') or '',
            'id_locataire':           d.get('id_locataire', '') or '',
            'locataire_nom':          (d.get('locataire_nom') or '').strip(),
            'loyer_hc_appele':        loyer_hc,
            'charges_appelees':       charges,
            'total_appele':           total_appele,
            'appel_du_mois':          appel_affiche_flux(d),
            'total_encaisse_reel':    encaisse,
            'statut_paiement':        d.get('statut_paiement', '') or '',
            'numero_quittance':       d.get('numero_quittance', '') or '',
            'type_document':          d.get('type_document', '') or '',
        })

    return {
        'loyers_attendus':       loyers_attendus,
        'loyers_encaisses':      loyers_encaisses,
        'ecart_loyer':           loyers_encaisses - loyers_attendus,
        'provisions_attendues':  provisions_attendues,
        'provisions_encaissees': provisions_encaissees,
        'ecart_provisions':      provisions_encaissees - provisions_attendues,
        'tva_attendue':          tva_attendue_totale,
        'tva_encaissee':         tva_encaissee_totale,
        'ecart_tva':             tva_encaissee_totale - tva_attendue_totale,
        'flux_lignes':           flux_lignes,
    }

def _section_b_charges_bien(id_bien: str, annee: int) -> list:
    """Documentation retirée de la version publique."""
    annee_str = f"{annee:04d}"
    try:
        rows = fetchall(
            """
            SELECT d.id_depense, d.date_depense, d.categorie, d.sous_categorie,
                   d.libelle, d.montant, d.id_bien, d.recuperable,
                   d.fournisseur, d.reference, d.notes
            FROM depenses d
            WHERE d.id_bien = ?
              AND substr(d.date_depense, 1, 4) = ?
              AND CAST(substr(d.date_depense, 1, 4) AS INTEGER) >= ?
              AND (d.archive = 0 OR d.archive IS NULL)
            """,
            (id_bien, annee_str, annee_plancher()),
        ) or []
    except Exception:
        rows = []

    agreg = {}
    for r in rows:
        d = _row_to_dict(r) or {}
        code = deduire_categorie_depense(d) or 'AUTRE_NON_RECUP'
        if code not in agreg:
            agreg[code] = {
                'code_categorie':  code,
                'libelle':         '',
                'total_centimes':  0,
                'recuperable':     0,
                'nb_lignes':       0,
                'ids_depenses':    [],
                'ordre_affichage': 999,
                'lignes':          [],
                'libelles_legacy': [],
            }
        montant = _safe_int(d.get('montant'))
        agreg[code]['total_centimes'] += montant
        agreg[code]['nb_lignes']      += 1
        agreg[code]['ids_depenses'].append(d.get('id_depense', ''))
        recup = _safe_int(d.get('recuperable'))
        if recup == 1:
            agreg[code]['recuperable'] = 1
        agreg[code]['lignes'].append({
            'id_depense':       d.get('id_depense', '') or '',
            'date_depense':     d.get('date_depense', '') or '',
            'libelle':          (d.get('libelle') or '').strip(),
            'fournisseur':      (d.get('fournisseur') or '').strip(),
            'sous_categorie':   (d.get('sous_categorie') or '').strip(),
            'recuperable':      recup,
            'montant_centimes': montant,
        })
        leg = (d.get('categorie') or '').strip()
        if leg and leg not in agreg[code]['libelles_legacy']:
            agreg[code]['libelles_legacy'].append(leg)

    for ligne in agreg.values():
        ligne['lignes'].sort(key=lambda x: x.get('date_depense', ''), reverse=True)

    if agreg:
        try:
            cat_rows = fetchall(
                "SELECT code, libelle, ordre_affichage, recuperable_default "
                "FROM categories_comptables"
            ) or []
            cat_map = {_row_to_dict(c)['code']: _row_to_dict(c) for c in cat_rows}
            for code, ligne in agreg.items():
                meta = cat_map.get(code)
                if meta:
                    ligne['libelle']         = meta.get('libelle') or code
                    ligne['ordre_affichage'] = _safe_int(meta.get('ordre_affichage')) or 999
                else:
                    ligne['libelle'] = code
        except Exception:
            for code, ligne in agreg.items():
                if not ligne['libelle']:
                    ligne['libelle'] = code

    return sorted(agreg.values(), key=lambda x: (x.get('ordre_affichage', 999), x.get('code_categorie', '')))

def _section_c_regularisations_bien(id_bien: str, annee: int) -> list:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return []
    try:
        rows = fetchall(
            """
            SELECT r.id_reg, r.annee, r.id_locataire,
                   r.charges_appelees, r.charges_reelles, r.ecart,
                   r.statut, r.statut_rapprochement,
                   r.total_decompte_syndic, r.date_envoi_decompte,
                   r.id_syndic, r.id_gestionnaire, r.notes,
                   loc.identite_complete AS locataire_nom,
                   syn.nom AS syndic_nom,
                   ges.nom AS gestionnaire_nom
            FROM regularisations_charges r
            LEFT JOIN locataires    loc ON r.id_locataire = loc.id_locataire
            LEFT JOIN syndics       syn ON r.id_syndic = syn.id_syndic
            LEFT JOIN gestionnaires ges ON r.id_gestionnaire = ges.id_gestionnaire
            WHERE loc.id_bien_affecte = ?
              AND r.annee >= ?
              AND r.annee = ?
              AND (r.archive = 0 OR r.archive IS NULL)
            ORDER BY r.annee DESC, r.id_reg
            """,
            (id_bien, annee_plancher(), annee),
        ) or []
    except Exception:
        rows = []

    resultat = []
    for r in rows:
        d = _row_to_dict(r) or {}
        id_reg = d.get('id_reg', '')
        resultat.append({
            'id_reg':                id_reg,
            'annee':                 _safe_int(d.get('annee')),
            'locataire_nom':         (d.get('locataire_nom') or '').strip(),
            'id_locataire':          d.get('id_locataire', '') or '',
            'syndic_nom':            (d.get('syndic_nom') or '').strip(),
            'id_syndic':             d.get('id_syndic', '') or '',
            'gestionnaire_nom':      (d.get('gestionnaire_nom') or '').strip(),
            'id_gestionnaire':       d.get('id_gestionnaire', '') or '',
            'total_decompte_syndic': _safe_int(d.get('total_decompte_syndic')),
            'charges_appelees':      _safe_int(d.get('charges_appelees')),
            'charges_reelles':       _safe_int(d.get('charges_reelles')),
            'ecart':                 _safe_int(d.get('ecart')),
            'statut_rapprochement':  d.get('statut_rapprochement') or 'non_rapproche',
            'statut':                d.get('statut') or '',
            'date_envoi_decompte':   d.get('date_envoi_decompte', '') or '',
            'lien_rapprochement':    f"/regularisations/{id_reg}/rapprochement",
        })
    return resultat

def _section_d_documents_bien(id_bien: str, annee: int) -> list:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return []
    try:
        rows = fetchall(
            """
            SELECT id_document, type_document, type_document_sous_type,
                   date_emission, nom_affiche, nom_fichier, statut,
                   annee_document, date_indexation, montant_cents
            FROM documents
            WHERE type_entite = 'bien'
              AND id_entite = ?
              AND (archive = 0 OR archive IS NULL)
              AND (
                    (annee_document IS NOT NULL AND annee_document >= ?)
                 OR (annee_document IS NULL AND (date_emission IS NULL OR date_emission = '' OR substr(date_emission, 1, 4) >= ?))
              )
            ORDER BY COALESCE(date_emission, date_indexation, '') DESC
            """,
            (id_bien, annee_plancher(), str(annee_plancher())),
        ) or []
    except Exception:
        rows = []

    resultat = []
    for r in rows:
        d = _row_to_dict(r) or {}
        resultat.append({
            'id_document':    d.get('id_document', '') or '',
            'type_document':  d.get('type_document', '') or '',
            'sous_type':      d.get('type_document_sous_type', '') or '',
            'date_document':  d.get('date_emission', '') or '',
            'libelle':        (d.get('nom_affiche') or d.get('nom_fichier') or '').strip(),
            'statut':         d.get('statut', '') or '',
            'annee_document': _safe_int(d.get('annee_document')),
        })
    return resultat

def _section_e_flux_bien(id_bien: str, annee: int) -> dict:
    """Documentation retirée de la version publique."""
    if not id_bien:
        return {'rapproches': [], 'non_rapproches': []}
    illisible = {'rapproches': [], 'non_rapproches': [], 'erreur_lecture': True}
    annee_str = f"{annee:04d}"
    try:
        rows = fetchall(
            """
            SELECT f.id_transaction, f.mois_facturation, f.date_encaissement,
                   f.total_appele, f.total_encaisse_reel,
                   f.statut_paiement, f.code_categorie, f.type_document,
                   f.numero_quittance, f.rapproche,
                   loc.identite_complete AS locataire_nom,
                   loc.id_locataire AS id_locataire
            FROM flux_financiers f
            LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
            WHERE loc.id_bien_affecte = ?
              AND substr(f.mois_facturation, 1, 4) = ?
              AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) >= ?
              AND (f.archive = 0 OR f.archive IS NULL)
            ORDER BY f.mois_facturation DESC
            """,
            (id_bien, annee_str, annee_plancher()),
        ) or []
    except Exception:
        import logging as _log_banq1  # noqa: PLC0415
        _log_banq1.exception("BANQ-1 : flux du bien %s illisibles (%s)", id_bien, annee)
        return illisible

    ids_flux = [(_row_to_dict(r) or {}).get('id_transaction', '') for r in rows]
    ids_flux = [x for x in ids_flux if x]
    rapproches_set = {
        (_row_to_dict(r) or {}).get('id_transaction')
        for r in rows if _safe_int((_row_to_dict(r) or {}).get('rapproche')) == 1
    }
    if ids_flux:
        try:
            ph = ','.join('?' for _ in ids_flux)
            rs = fetchall(
                f"SELECT DISTINCT id_flux FROM rapprochements "
                f"WHERE id_flux IN ({ph}) AND type_flux = 'flux_loyer'",
                tuple(ids_flux),
            ) or []
            for x in rs:
                xd = _row_to_dict(x) or {}
                if xd.get('id_flux'):
                    rapproches_set.add(xd['id_flux'])
        except Exception:
            import logging as _log_banq1  # noqa: PLC0415
            _log_banq1.exception("BANQ-1 : rapprochements du bien %s illisibles (%s)", id_bien, annee)
            return illisible
    from db.rapprochement_loyers import loyers_confirmes_par_un_virement  # noqa: PLC0415
    rapproches_set |= loyers_confirmes_par_un_virement(x for x in ids_flux if x not in rapproches_set)

    rapproches = []
    non_rapproches = []
    for r in rows:
        d = _row_to_dict(r) or {}
        idt = d.get('id_transaction', '') or ''
        ligne = {
            'id_transaction':       idt,
            'mois_facturation':     d.get('mois_facturation', '') or '',

            'date_paiement_reel':   d.get('date_encaissement', '') or '',
            'locataire_nom':        (d.get('locataire_nom') or '').strip(),
            'id_locataire':         d.get('id_locataire', '') or '',
            'total_appele':         _safe_int(d.get('total_appele')),
            'total_encaisse_reel':  _safe_int(d.get('total_encaisse_reel')),
            'statut_paiement':      d.get('statut_paiement', '') or '',
            'numero_quittance':     d.get('numero_quittance', '') or '',
            'type_document':        d.get('type_document', '') or '',
        }
        if idt in rapproches_set:
            rapproches.append(ligne)
        else:
            non_rapproches.append(ligne)

    return {
        'rapproches':     rapproches,
        'non_rapproches': non_rapproches,
    }

def _section_f_solde_bien(section_a: dict, section_b: list) -> dict:
    """Documentation retirée de la version publique."""
    total_entrant = (_safe_int(section_a.get('loyers_encaisses')) + _safe_int(section_a.get('provisions_encaissees'))
                     + _safe_int(section_a.get('tva_encaissee')))
    total_sortant = sum(_safe_int(c.get('total_centimes')) for c in (section_b or []))
    return {
        'total_entrant_centimes': total_entrant,
        'total_sortant_centimes': total_sortant,
        'solde_centimes':         total_entrant - total_sortant,
    }

def synthese_bien(id_bien: str, annee: int) -> dict:
    """Documentation retirée de la version publique."""

    if annee is None or annee < annee_plancher():
        annee = annee_plancher()

    bien = _bien_metadata(id_bien)
    if not bien:
        return {
            'bien':              None,
            'societe':           None,
            'locataire':         None,
            'annee':             annee,
            'A_revenus':         {'loyers_attendus': 0, 'loyers_encaisses': 0, 'ecart_loyer': 0,
                                  'provisions_attendues': 0, 'provisions_encaissees': 0,
                                  'ecart_provisions': 0, 'tva_attendue': 0, 'tva_encaissee': 0, 'ecart_tva': 0,
                                  'flux_lignes': []},
            'B_charges':         [],
            'C_regularisations': [],
            'D_documents':       [],
            'E_flux':            {'rapproches': [], 'non_rapproches': []},
            'F_solde':           {'total_entrant_centimes': 0, 'total_sortant_centimes': 0, 'solde_centimes': 0},
        }

    societe = _societe_metadata(bien.get('id_societe'))
    locataire = _locataire_actif_pour_bien(id_bien, annee)
    section_a = _section_a_revenus_bien(id_bien, annee)
    section_b = _section_b_charges_bien(id_bien, annee)
    section_c = _section_c_regularisations_bien(id_bien, annee)
    section_d = _section_d_documents_bien(id_bien, annee)
    section_e = _section_e_flux_bien(id_bien, annee)
    section_f = _avec_frais_rembourses(
        _avec_regularisations(_section_f_solde_bien(section_a, section_b), _regularisations_payees(annee, None, id_bien)),
        _frais_rembourses(annee, None, id_bien))

    return {
        'bien':              bien,
        'societe':           societe,
        'locataire':         locataire,
        'annee':             annee,
        'A_revenus':         section_a,
        'B_charges':         section_b,
        'C_regularisations': section_c,
        'D_documents':       section_d,
        'E_flux':            section_e,
        'F_solde':           section_f,
    }
