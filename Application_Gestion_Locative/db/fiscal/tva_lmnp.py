"""Documentation retirée de la version publique."""
import calendar

from db.core import get_db_context
from ._commun import _arrondi_demi_haut
from .creances import flux_dus, recettes_dues




def _libelle_periode_tva(mois_aaaa_mm, granularite):
    """Documentation retirée de la version publique."""
    annee_p, mois_p = mois_aaaa_mm.split('-')
    if granularite == 'trimestre':
        trimestre = (int(mois_p) - 1) // 3 + 1
        return f"{annee_p}-T{trimestre}"
    return mois_aaaa_mm





TYPES_ACTIVITE_LUS_PAR_LE_MICRO_BIC = ('tourisme_classe', 'tourisme_non_classe')


def _libelle_type_activite(code):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import TYPES_ACTIVITE_LMNP_CHOIX
    return dict(TYPES_ACTIVITE_LMNP_CHOIX).get(code, code)


def _mois_hors_exercice(libelle, mois_liste):
    """Documentation retirée de la version publique."""
    annee_p, suite = libelle.split('-')
    if suite.startswith('T'):
        premier = (int(suite[1]) - 1) * 3 + 1
        mois = [f"{annee_p}-{m:02d}" for m in range(premier, premier + 3)]
    else:
        mois = [libelle]
    return [m for m in mois if m not in mois_liste]





from fractions import Fraction

from db.tva_exigibilite import societe_concernee_tva
from db.tva_nature_loyer import NATURE_HT, NATURE_NON_SOUMIS, NATURE_TTC
from .encaissements import encaisse_societe
from .exercice import bornes_exercice

def biens_avec_loyers(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    recettes = recettes_dues(conn, id_societe, debut, fin)
    ids = {i for i, r in recettes.items() if r['nb_flux']}
    for ligne in conn.execute("SELECT id_bien FROM biens WHERE id_societe = ? ORDER BY id_bien", (id_societe,)).fetchall():
        if encaisse_societe(id_societe, debut, fin, id_bien=ligne['id_bien'])['ttc'] != 0:
            ids.add(ligne['id_bien'])
    return ids, recettes


def regime_carte_tva(societe, conn=None):
    """Documentation retirée de la version publique."""
    if not societe:
        return None
    from .par_regime import regime_lu_par_la_synthese
    soc = dict(societe)
    regime = regime_lu_par_la_synthese(soc)
    if regime not in ('IS', 'LMNP', 'LMP'):
        return None
    if not societe_concernee_tva({'id_societe': soc.get('id_societe'), 'assujetti_tva': soc.get('assujetti_tva')}, conn):
        return None
    return 'IS' if regime == 'IS' else 'LMNP'


def societe_tva_collectee_is(societe):
    """Documentation retirée de la version publique."""
    return regime_carte_tva(societe) == 'IS'


def mois_de_l_exercice(debut, fin):
    """Documentation retirée de la version publique."""
    annee, mois, jour = int(debut[:4]), int(debut[5:7]), int(debut[8:10])
    if jour != 1:
        mois += 1
    sortie = []
    while True:
        if mois == 13:
            annee, mois = annee + 1, 1
        premier = f"{annee:04d}-{mois:02d}-01"
        if premier > fin:
            return sortie
        sortie.append(f"{annee:04d}-{mois:02d}")
        mois += 1


def tva_du_loyer(montant, taux_pdm, nature):
    """Documentation retirée de la version publique."""
    if nature == NATURE_HT:
        return _arrondi_demi_haut(montant * taux_pdm, 10000)
    if nature == NATURE_TTC:
        return _arrondi_demi_haut(montant * taux_pdm, 10000 + taux_pdm)
    raise ValueError(f"Nature de loyer inconnue pour le calcul de la TVA : {nature!r}")


def part_ttc_du_paiement(paye, loyer_appele, provisions_appelees, taux_pdm, forfait=0):
    """Documentation retirée de la version publique."""
    L, C, p, F = int(loyer_appele or 0), int(provisions_appelees or 0), int(taux_pdm), int(forfait or 0)
    if F and not 0 <= F <= C:
        raise ValueError(f"Forfait hors de 0..provisions : {F} pour {C} centimes de provisions")
    base = L + F
    dessous = base * (10000 + p) + (C - F) * 10000
    if L + C <= 0 or dessous <= 0:
        return Fraction(int(paye))
    return Fraction(int(paye) * base * (10000 + p), dessous)


def tva_de_la_part(part, taux_pdm):
    """Documentation retirée de la version publique."""
    part = Fraction(part)
    return _arrondi_demi_haut(part.numerator * taux_pdm, part.denominator * (10000 + taux_pdm))


def _base_et_refus(conn, contexte, id_locataire, loyer, charges):
    """Documentation retirée de la version publique."""
    from .tva_echeance import (A_RENSEIGNER_BAIL, BLOQUE_FORFAIT_TTC, BLOQUE_TTC_CHARGES, IMPOTS_INCOHERENTS,
                               parametres_bail_tva, tva_echeance)
    e = tva_echeance(loyer, charges, 0, contexte, **parametres_bail_tva(conn, id_locataire, charges))
    if e.statut in (A_RENSEIGNER_BAIL, IMPOTS_INCOHERENTS):
        return 0, 'bail'
    if e.statut in (BLOQUE_TTC_CHARGES, BLOQUE_FORFAIT_TTC):
        return 0, 'ttc_charges'
    return e.charges_dans_base, None


def _calcul_bien_mois(conn, id_societe, bien, mois, variante, contexte=None):
    """Documentation retirée de la version publique."""
    from .tva_echeance import contexte_tva_du_bien
    if contexte is None:
        contexte = contexte_tva_du_bien(conn, bien['id_bien'])
    p = int(round(bien['taux_tva'] * 100))
    d0 = f"{mois}-01"
    d1 = f"{mois}-{calendar.monthrange(int(mois[:4]), int(mois[5:7]))[1]:02d}"
    ht = bien['nature'] == NATURE_HT
    refus = set()
    fautifs = set()
    trimestriels = set()
    reglages = {}
    from db.avis_periodicite import bail_trimestriel
    appeles = []
    for fl in flux_dus(conn, id_societe, d0, d1, bien['id_bien']):
        b, motif = _base_et_refus(conn, contexte, fl['id_locataire'], fl['loyer_hc'], fl['provisions'])
        appeles.append((fl['loyer_hc'], b))
        if motif:
            refus.add(motif)
            if motif == 'bail' and fl['id_locataire']:
                fautifs.add(fl['id_locataire'])
        if fl['id_locataire']:
            if fl['id_locataire'] not in reglages:
                reglages[fl['id_locataire']] = bail_trimestriel(conn, fl['id_locataire'])
            if reglages[fl['id_locataire']]:
                refus.add('avis_trimestriel')
                trimestriels.add(fl['id_locataire'])
    lu = encaisse_societe(id_societe, d0, d1, id_bien=bien['id_bien'], par_flux=True)
    payes = []
    for e in lu['par_flux']:
        b, motif = _base_et_refus(conn, contexte, e.get('id_locataire'), e['loyer_appele'], e['provisions_appelees'])
        payes.append(b)
        if motif:
            refus.add(motif)
            if motif == 'bail' and e.get('id_locataire'):
                fautifs.add(e['id_locataire'])
        if e.get('id_locataire'):
            if e['id_locataire'] not in reglages:
                reglages[e['id_locataire']] = bail_trimestriel(conn, e['id_locataire'])
            if reglages[e['id_locataire']]:
                refus.add('avis_trimestriel')
                trimestriels.add(e['id_locataire'])
    if variante == 'debits':
        L = sum(loyer for loyer, _b in appeles)
        base = L + sum(b for _loyer, b in appeles) if ht else L
        tva = tva_du_loyer(base, p, bien['nature'])
        ttc = base + tva if ht else L
        return {'ttc': ttc, 'ht': ttc - tva, 'tva': tva, 'temoins': 0, 'provisions_negatives': [], 'refus': refus,
                'locataires_bail': fautifs, 'locataires_trimestriels': trimestriels}
    if ht:
        somme = sum((part_ttc_du_paiement(e['paye'], e['loyer_appele'], e['provisions_appelees'], p, forfait=b)
                     for e, b in zip(lu['par_flux'], payes)), Fraction(0))
    else:
        somme = Fraction(lu['loyer'] + lu['tva'])
    tva = tva_de_la_part(somme, p)
    ttc = _arrondi_demi_haut(somme.numerator, somme.denominator)

    negatifs = [e['id_transaction'] for e in lu['par_flux'] if int(e['provisions_appelees'] or 0) < 0] if ht else []
    return {'ttc': ttc, 'ht': ttc - tva, 'tva': tva, 'provisions_negatives': negatifs, 'refus': refus, 'locataires_bail': fautifs,
            'locataires_trimestriels': trimestriels,
            'temoins': lu['temoins']['sans_date']['nb'] + lu['temoins']['a_confirmer']['nb']}


def _tva_collectee_par_nature(annee, id_societe, granularite, variante, regime_tva):
    """Documentation retirée de la version publique."""
    if variante not in ('encaissements', 'debits'):
        raise ValueError(f"Variante de TVA inconnue : {variante!r}")
    if granularite not in ('annee', 'trimestre', 'mois'):
        granularite = 'annee'
    from .tva_echeance import contextes_tva_societe
    with get_db_context() as conn:
        exercice = bornes_exercice(conn, id_societe, annee)
        ids, _recettes = biens_avec_loyers(conn, id_societe, exercice['debut'], exercice['fin'])
        etats = etats_tva_biens(conn, id_societe, ids)
        concernee = _societe_concernee(conn, id_societe)
        calculables = [e for e in etats if e['etat'] == ETAT_TAXE and e['nature'] in (NATURE_HT, NATURE_TTC)]
        a_renseigner = [{'id_bien': e['id_bien'], 'adresse': e['adresse'], 'motif': e['motif']}
                        for e in etats if e['etat'] == ETAT_A_RENSEIGNER]
        a_renseigner += [{'id_bien': e['id_bien'], 'adresse': e['adresse'], 'motif': MOTIF_NATURE}
                         for e in etats if e['etat'] == ETAT_TAXE and e not in calculables]
        contextes = contextes_tva_societe(conn, id_societe)
        activites = {r['id_bien']: (r['type_activite_lmnp'] or '')
                     for r in conn.execute("SELECT id_bien, type_activite_lmnp FROM biens WHERE id_societe = ?",
                                           (id_societe,)).fetchall()}
        non_soumis = [{'id_bien': e['id_bien'], 'adresse': e['adresse']} for e in etats
                      if concernee and e['nature'] == NATURE_NON_SOUMIS and e['taux_tva'] <= 0 and e['a_des_loyers']
                      and e['motif'] != MOTIF_TAUX_ILLISIBLE]
        mois_liste = mois_de_l_exercice(exercice['debut'], exercice['fin'])
        periodes_acc = {}
        for m in mois_liste:
            periodes_acc.setdefault(_libelle_periode_tva(m, granularite), {'loyers_ht': 0, 'tva': 0})
        detail = []
        temoins = 0
        noms_mois = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre',
                     'novembre', 'décembre')
        negatives = []
        for e in calculables:
            ttc = ht = tva = 0
            lignes = [(m, _calcul_bien_mois(conn, id_societe, e, m, variante, contextes.get(e['id_bien'])))
                      for m in mois_liste]
            refus = set().union(*(r['refus'] for _m, r in lignes))
            if refus:
                entree = {'id_bien': e['id_bien'], 'adresse': e['adresse'],
                          'motif': 'bail' if 'bail' in refus else ('ttc_charges' if 'ttc_charges' in refus else 'avis_trimestriel')}
                fautifs = set().union(*(r['locataires_bail'] for _m, r in lignes))
                if 'bail' in refus and fautifs:
                    entree['id_locataire'] = min(fautifs)
                trimestriels = set().union(*(r['locataires_trimestriels'] for _m, r in lignes))
                if entree['motif'] == 'avis_trimestriel' and trimestriels:
                    entree['id_locataire'] = min(trimestriels)
                a_renseigner.append(entree)
                continue
            for m, r in lignes:
                ttc += r['ttc']
                ht += r['ht']
                tva += r['tva']
                temoins += r['temoins']
                for id_flux in r['provisions_negatives']:
                    if not any(n['id_flux'] == id_flux for n in negatives):
                        negatives.append({'id_bien': e['id_bien'], 'adresse': e['adresse'], 'mois': m,
                                          'libelle_mois': f"{noms_mois[int(m[5:7]) - 1]} {m[:4]}", 'id_flux': id_flux})
                acc = periodes_acc[_libelle_periode_tva(m, granularite)]
                acc['loyers_ht'] += r['ht']
                acc['tva'] += r['tva']
            detail.append({'id_bien': e['id_bien'], 'adresse': e['adresse'], 'taux_tva': e['taux_tva'],
                           'nature': e['nature'], 'activite': activites.get(e['id_bien'], ''),
                           'loyers_ttc': ttc, 'loyers_ht': ht, 'tva': tva})
    a_renseigner.sort(key=lambda x: x['id_bien'])
    periodes = []
    if granularite != 'annee' and detail:
        periodes = [{'periode': lib, 'loyers_ht': v['loyers_ht'], 'tva': v['tva'],
                     'mois_hors_exercice': _mois_hors_exercice(lib, mois_liste),
                     **({'bien_a_renseigner': True} if a_renseigner else {})} for lib, v in periodes_acc.items()]
    return {
        'regime_tva': regime_tva,
        'exigibilite': variante,
        'granularite': granularite,
        'exercice': {'annee': exercice['annee'], 'debut': exercice['debut'], 'fin': exercice['fin'],
                     'libelle': exercice['libelle']},
        'tva_collectee': sum(d['tva'] for d in detail),
        'nb_biens_assujettis': len(detail),
        'has_assujetti': any(e['etat'] == ETAT_TAXE for e in etats),
        'detail': detail,
        'periodes': periodes,
        'a_renseigner': a_renseigner,
        'total_incomplet': bool(a_renseigner),
        'non_soumis_avec_loyers': non_soumis,
        'temoins_sans_date': temoins,
        'provisions_negatives': negatives,
    }


def get_tva_collectee_is(annee, id_societe, granularite='annee', variante='encaissements'):
    """Documentation retirée de la version publique."""
    return _tva_collectee_par_nature(annee, id_societe, granularite, variante, 'IS')


def _tva_collectee_lmnp_variante(annee, id_societe, granularite, variante):
    """Documentation retirée de la version publique."""
    if variante not in ('encaissements', 'debits'):
        raise ValueError(f"Variante de TVA inconnue : {variante!r}")
    if granularite not in ('annee', 'trimestre', 'mois'):
        granularite = 'annee'
    with get_db_context() as conn:
        concernee = _societe_concernee(conn, id_societe)
        if not concernee:
            exercice = bornes_exercice(conn, id_societe, annee)
            hors = []
            for b in conn.execute("SELECT id_bien, adresse_complete, taux_tva, type_activite_lmnp, archive FROM biens "
                                  "WHERE id_societe = ? ORDER BY id_bien", (id_societe,)).fetchall():
                if b['archive'] not in (None, 0, '0', ''):
                    continue
                if (taux_lisible(b['taux_tva']) or 0) != 0 or taux_lisible(b['taux_tva']) is None or str(b['type_activite_lmnp'] or '') != '':
                    entree = {'id_bien': b['id_bien'], 'adresse': b['adresse_complete'] or b['id_bien']}
                    if str(b['type_activite_lmnp'] or '') in TYPES_ACTIVITE_LUS_PAR_LE_MICRO_BIC:
                        entree['sert_au_micro_bic'] = True
                        entree['libelle_type_activite'] = _libelle_type_activite(str(b['type_activite_lmnp']))
                    hors.append(entree)
    if concernee:
        calcul = _tva_collectee_par_nature(annee, id_societe, granularite, variante, 'LMNP')
        calcul['societe_concernee'] = True
        calcul['biens_hors_assujettissement'] = []
        return calcul
    return {
        'regime_tva': 'LMNP',
        'exigibilite': variante,
        'granularite': granularite,
        'exercice': {'annee': exercice['annee'], 'debut': exercice['debut'], 'fin': exercice['fin'],
                     'libelle': exercice['libelle']},
        'tva_collectee': 0,
        'nb_biens_assujettis': 0,
        'has_assujetti': False,
        'detail': [],
        'periodes': [],
        'a_renseigner': [],
        'total_incomplet': False,
        'non_soumis_avec_loyers': [],
        'temoins_sans_date': 0,
        'provisions_negatives': [],
        'societe_concernee': False,
        'biens_hors_assujettissement': hors,
    }


def get_tva_collectee_lmnp(annee, id_societe, granularite='annee'):
    """Documentation retirée de la version publique."""
    return _tva_collectee_lmnp_variante(annee, id_societe, granularite, 'encaissements')


def get_tva_collectee_lmnp_debits(annee, id_societe, granularite='annee'):
    """Documentation retirée de la version publique."""
    return _tva_collectee_lmnp_variante(annee, id_societe, granularite, 'debits')


def points_tva_des_loyers(annee, id_societe):
    """Documentation retirée de la version publique."""
    from db.entites import get_societe
    regime = regime_carte_tva(get_societe(id_societe)) if id_societe else None
    if regime is None:
        return None
    calcul = _tva_collectee_par_nature(annee, id_societe, 'annee', 'encaissements', regime)
    return {'annee': int(annee), 'provisions_negatives': list(calcul['provisions_negatives']),
            'carte_incomplete': bool(calcul['total_incomplet'])}




from .tva_etat_bien import (ETAT_A_RENSEIGNER, ETAT_HORS_CHAMP, ETAT_TAXE, MOTIF_CONTRADICTION, MOTIF_NATURE,   # noqa: E402,F401
                            MOTIF_TAUX, MOTIF_TAUX_ILLISIBLE, _societe_concernee, etat_tva_bien, etats_tva_biens,
                            taux_lisible)
