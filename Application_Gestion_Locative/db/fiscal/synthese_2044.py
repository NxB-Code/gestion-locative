"""Documentation retirée de la version publique."""
from db.core import get_db_context
from .regimes_fiscaux import REGIMES_FISCAUX
from ._commun import CODE_POINT_FRAIS_BANCAIRES
from .moteur_ir import (  # noqa: F401 -- ré-exports : `from db.fiscal.synthese_2044 import travaux_payes_par_bien`...
    travaux_payes_par_bien, travaux_sans_date_paiement,
    alerte_travaux_sans_date_paiement, alerte_part_teom_non_saisie,
    _ventiler_loyers_et_provisions,
    calculer_ir, presenter_2044, resultat_ir,
)








CASES_DETAIL = ('211', '221', '222', '223', '224', '225', '227', '229', '230', '250')
_CASES_CHARGES = ('221', '222', '223', '224', '225', '227', '229', '250')

COLONNES_OPTIONNELLES = ('222', '225', '229', '230')



CASES_COLONNES_BIC = ('recup', 'autres')
TOUTES_CASES = CASES_DETAIL + CASES_COLONNES_BIC


def _ligne_detail(soc, regime, source, id_bien, adresse, cases, tresorerie, total_charges, revenu_net,
                  part_societe=False):
    """Documentation retirée de la version publique."""
    t = tresorerie or {}

    def montant(code):
        return cases.get(code) or 0

    return {
        'id_bien': id_bien, 'adresse': adresse,
        'id_societe': soc['id_societe'] if soc else '', 'societe': soc['nom_societe'] if soc else None,
        'regime': regime, 'source': source, 'est_part_societe': part_societe, 'declaree': source != 'tresorerie',
        'cases': {code: cases.get(code) for code in TOUTES_CASES},
        'total_charges': total_charges, 'revenu_net': revenu_net,

        'loyers_appeles': int(t.get('loyers_appeles') or 0),
        'loyers_encaisses': int(t.get('encaisse_ttc') or 0),
        'charges_encaissees': int(t.get('charges_appelees') or 0),

        'loyers_bruts': montant('211'), 'taxe_fonciere': montant('227'), 'assurance': montant('223'),
        'interet_emprunt': montant('250'), 'frais_gestion': montant('221'), 'travaux': montant('224'),
    }


def _lignes_ir(soc, biens_soc, calcul):
    """Documentation retirée de la version publique."""
    par_bien = calcul['par_bien']
    tresorerie = calcul['tresorerie_par_bien']
    lignes = []
    for b in biens_soc:
        cases = {code: par_bien[b['id_bien']][code] for code in CASES_DETAIL}
        charges = sum(cases[code] for code in _CASES_CHARGES) - cases['230']
        ligne = _ligne_detail(soc, 'IR', 'ir', b['id_bien'], b['adresse_complete'], cases,
                              tresorerie[b['id_bien']], charges, cases['211'] - charges)

        if par_bien[b['id_bien']].get('pret_gratuit'):
            ligne['pret_gratuit'] = True
            ligne['charges_payees_pret'] = sum(
                t['total'] for t in (calcul.get('temoins') or {}).get('biens_pretes_gratuitement') or [] if t['id_bien'] == b['id_bien'])


        if par_bien[b['id_bien']].get('pret_gratuit_partiel'):
            ligne['pret_gratuit_partiel'] = dict(par_bien[b['id_bien']]['pret_gratuit_partiel'])
            ligne['charges_non_deductibles_pret'] = sum(
                t['total'] for t in (calcul.get('temoins') or {}).get('biens_pretes_gratuitement') or []
                if t['id_bien'] == b['id_bien'] and t.get('partiel'))

        if par_bien[b['id_bien']].get('meuble_hors_2044'):
            ligne['meuble_hors_2044'] = True
        lignes.append(ligne)



    part = {code: par_bien[''][code] for code in CASES_DETAIL}


    frais_bancaires = sum(p['montant'] for p in (calcul.get('temoins') or {}).get('points_information') or []
                          if p.get('code') == CODE_POINT_FRAIS_BANCAIRES)
    if any(part.values()) or frais_bancaires:
        charges = sum(part[code] for code in _CASES_CHARGES) - part['230']
        ligne_part = _ligne_detail(soc, 'IR', 'ir', '', None, part, None, charges, part['211'] - charges,
                                   part_societe=True)
        if frais_bancaires:
            ligne_part['frais_bancaires_forfait'] = frais_bancaires
        lignes.append(ligne_part)
    return lignes


def _lignes_regime(soc, regime, vue):
    """Documentation retirée de la version publique."""
    if not vue:
        return []
    micro = regime == 'Micro-foncier'
    lignes = []
    for l in vue['lignes']:
        cases = {'211': l['loyers_bruts']}
        if not micro:


            cases.update({'221': l['frais_gestion'], '223': l['assurance'], '224': l['travaux'],
                          '227': l['taxe_fonciere'], '229': l['copro'], '250': l['interet_emprunt'],
                          'recup': l['charges_encaissees']})
        tresorerie = {'loyers_appeles': l['loyers_appeles'], 'encaisse_ttc': l['loyers_encaisses'],
                      'charges_appelees': l['charges_encaissees']}
        lignes.append(_ligne_detail(soc, regime, 'micro' if micro else 'bic', l['id_bien'], l['adresse'], cases,
                                    tresorerie, None if micro else l['total_charges'],
                                    None if micro else l['revenu_net']))
    if not micro:
        hors_bien = vue['depenses_hors_bien']
        if hors_bien:
            lignes.append(_ligne_detail(soc, regime, 'bic', '', None, {'autres': hors_bien}, None, hors_bien,
                                        -hors_bien, part_societe=True))
    return lignes


def _somme_cases(code, elements):
    """Documentation retirée de la version publique."""
    valeurs = [c[code] for c in elements if c[code] is not None]
    return sum(valeurs) if valeurs else None


def _total_detail(lignes):
    """Documentation retirée de la version publique."""
    return {
        'cases': {code: _somme_cases(code, [l['cases'] for l in lignes]) for code in TOUTES_CASES},
        'total_charges': sum(l['total_charges'] or 0 for l in lignes),
        'revenu_net': sum(l['revenu_net'] or 0 for l in lignes),
        'loyers_appeles': sum(l['loyers_appeles'] for l in lignes),
        'loyers_encaisses': sum(l['loyers_encaisses'] for l in lignes),
        'charges_encaissees': sum(l['charges_encaissees'] for l in lignes),
    }


def get_synthese_fiscale(annee, calculs_ir=None):
    """Documentation retirée de la version publique."""
    from .par_regime import get_synthese_fiscale_v2
    if calculs_ir is None:
        calculs_ir = {}
    with get_db_context() as conn:
        societes = [dict(r) for r in conn.execute(
            "SELECT id_societe, nom_societe, regime_fiscal FROM societes ORDER BY id_societe").fetchall()]
        biens = [dict(r) for r in conn.execute(
            "SELECT id_bien, adresse_complete, id_societe FROM biens ORDER BY id_bien").fetchall()]

        flux_sans_societe = {r['id_bien']: {
            'loyers_appeles': r['loyers_appeles'], 'encaisse_ttc': r['encaisse_ttc'],
            'charges_appelees': r['charges_appelees']} for r in conn.execute("""
            SELECT b.id_bien,
                   COALESCE(SUM(f.loyer_hc_appele),0)     AS loyers_appeles,
                   COALESCE(SUM(f.total_encaisse_reel),0) AS encaisse_ttc,
                   COALESCE(SUM(f.charges_appelees),0)    AS charges_appelees
            FROM biens b
            LEFT JOIN locataires l ON l.id_bien_affecte = b.id_bien
            LEFT JOIN flux_financiers f ON f.id_locataire = l.id_locataire
                                       AND f.mois_facturation LIKE ?
                                       AND f.archive = 0
            WHERE NOT EXISTS (SELECT 1 FROM societes s WHERE s.id_societe = b.id_societe)
            GROUP BY b.id_bien
            ORDER BY b.id_bien
        """, (f"{annee}-%",)).fetchall()}

    groupes = []
    for soc in societes:
        regime = (soc['regime_fiscal'] or 'IR').strip() or 'IR'
        if regime not in REGIMES_FISCAUX:
            regime = 'IR'
        biens_soc = [b for b in biens if b['id_societe'] == soc['id_societe']]
        if regime == 'IR':
            calculs_ir[soc['id_societe']] = resultat_ir(soc['id_societe'], annee, calculs_ir.get(soc['id_societe']))
            lignes = _lignes_ir(soc, biens_soc, calculs_ir[soc['id_societe']])
            source, revenu_declare = 'ir', None
        else:
            vues = get_synthese_fiscale_v2(annee, id_societe=soc['id_societe'], resultats_ir=calculs_ir)['societes']
            vue = vues[0] if vues else None
            lignes = _lignes_regime(soc, regime, vue)
            source = 'micro' if regime == 'Micro-foncier' else 'bic'
            revenu_declare = vue['totaux']['revenu_imposable'] if (vue and source == 'micro') else None
        if not lignes:
            continue
        total = _total_detail(lignes)
        if revenu_declare is not None:
            total['revenu_net'] = revenu_declare
        groupes.append({'id_societe': soc['id_societe'], 'nom_societe': soc['nom_societe'], 'regime': regime,
                        'source': source, 'lignes': lignes, 'total': total})
    sans_societe = [_ligne_detail(None, '', 'tresorerie', b['id_bien'], b['adresse_complete'], {},
                                  flux_sans_societe.get(b['id_bien']), None, None)
                    for b in biens if b['id_bien'] in flux_sans_societe]
    if sans_societe:
        groupes.append({'id_societe': '', 'nom_societe': 'Sans société', 'regime': '', 'source': 'tresorerie',
                        'lignes': sans_societe, 'total': _total_detail(sans_societe)})

    lignes_toutes = [l for g in groupes for l in g['lignes']]


    types = {g['source'] for g in groupes if g['source'] != 'tresorerie'}
    total_fiscal = len(types) <= 1
    declarees = [g for g in groupes if g['source'] != 'tresorerie']
    total = {
        'cases': ({code: _somme_cases(code, [g['total']['cases'] for g in declarees]) for code in TOUTES_CASES}
                  if total_fiscal else None),
        'total_charges': sum(g['total']['total_charges'] for g in declarees) if total_fiscal else None,
        'revenu_net': sum(g['total']['revenu_net'] for g in declarees) if total_fiscal else None,

        'loyers_appeles': sum(g['total']['loyers_appeles'] for g in groupes),
        'loyers_encaisses': sum(g['total']['loyers_encaisses'] for g in groupes),
        'charges_encaissees': sum(g['total']['charges_encaissees'] for g in groupes),
    }
    colonnes_visibles = [code for code in COLONNES_OPTIONNELLES if any(l['cases'][code] for l in lignes_toutes)]
    if any(l['source'] == 'bic' for l in lignes_toutes):
        colonnes_visibles.append('recup')
    if any(l['cases']['autres'] for l in lignes_toutes):
        colonnes_visibles.append('autres')
    return {
        'annee': annee,
        'societes': groupes,
        'lignes': lignes_toutes,
        'colonnes_visibles': colonnes_visibles,
        'total_fiscal': total_fiscal,
        'total': total,

        'total_loyers_bruts':     total['cases']['211'] if total_fiscal else None,
        'total_charges':          total['total_charges'],
        'revenu_foncier_net':     total['revenu_net'],
        'total_loyers_appeles':   total['loyers_appeles'],
        'total_loyers_encaisses': total['loyers_encaisses'],
        'base_imposable':         total['revenu_net'],
    }





def get_synthese_2044(id_societe, annee, resultat=None):
    """Documentation retirée de la version publique."""
    return presenter_2044(resultat_ir(id_societe, annee, resultat))
