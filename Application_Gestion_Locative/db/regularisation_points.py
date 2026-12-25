"""Documentation retirée de la version publique."""
from db.core import get_db_context, fetchone
from services.refus_metier import message_pour_utilisateur

TEXTE_AVANT_PLANCHER = (" Dépense antérieure au plancher, non modifiable : la régularisation de cette année "
                        "se saisit à la main.")

def annoter_plancher(points, conn=None):
    """Documentation retirée de la version publique."""
    from db.plancher import date_plancher
    ids = set()
    for p in points:
        if p.get('id_depense'):
            ids.add(p['id_depense'])
        ids.update(p.get('ids_depenses') or [])
    if not ids:
        return points
    liste = sorted(ids)
    marques = ','.join('?' * len(liste))
    if conn is None:
        with get_db_context() as c:
            dates = {r['id_depense']: (r['date_depense'] or '') for r in c.execute(
                f"SELECT id_depense, date_depense FROM depenses WHERE id_depense IN ({marques})", liste).fetchall()}
            plancher = date_plancher(c)
    else:
        dates = {r['id_depense']: (r['date_depense'] or '') for r in conn.execute(
            f"SELECT id_depense, date_depense FROM depenses WHERE id_depense IN ({marques})", liste).fetchall()}
        plancher = date_plancher(conn)

    def _modifiable(id_dep):
        return dates.get(id_dep, '') >= plancher

    resultat = []
    for p in points:
        visees = ([p['id_depense']] if p.get('id_depense') else []) + list(p.get('ids_depenses') or [])
        if not visees:
            resultat.append(p)
            continue
        q = dict(p)
        q['lien_modification'] = bool(p.get('id_depense')) and _modifiable(p['id_depense'])
        q['ids_modifiables'] = [i for i in (p.get('ids_depenses') or []) if _modifiable(i)]
        if not all(_modifiable(i) for i in visees):
            q['message'] = p['message'] + TEXTE_AVANT_PLANCHER
            if not q['lien_modification'] and not q['ids_modifiables'] and p['niveau'] == 'bloquant':
                q['niveau'] = 'a_verifier'
        resultat.append(q)
    return resultat

def controle_enregistrement_a1(f, annee, lignes_ventilation):
    """Documentation retirée de la version publique."""
    from db.loyers import calcul_charges_appelees, lire_cle_teom, composer_pour_enregistrement, CLE_ENREGISTREE, NIVEAU_BLOQUANT
    from helpers import cents_to_euros, euros_to_cents_ou_none, montant_fr
    from services.annees_regularisation import est_parti, loyers_a_creer
    id_loc = (f.get('id_locataire') or '').strip()
    res = {'refus': None, 'extra': {}, 'cle_pdm': None, 'cle_posee': 'cle_teom' in f, 'composition': None}
    try:
        res['cle_pdm'] = lire_cle_teom(f.get('cle_teom'))
    except ValueError as e:

        motif = message_pour_utilisateur(e)
        res['refus'] = f"{motif} Rien n'a été enregistré : corrigez la part du local, ou videz le champ."
        return res
    lignes = lignes_ventilation or []
    comp = composer_pour_enregistrement(id_loc, annee, lignes, res['cle_pdm'] if res['cle_posee'] else CLE_ENREGISTREE)
    res['composition'] = comp

    manque = loyers_a_creer(id_loc, annee)
    if manque and euros_to_cents_ou_none(f.get('charges_appelees') or '0') == calcul_charges_appelees(id_loc, annee):
        return {**res, 'refus': f"Dossier non enregistré. {manque}", 'brut': True, 'extra': {'bilan_de_sortie': id_loc}}
    bloquants = [p['message'] for p in comp['points'] if p['niveau'] == NIVEAU_BLOQUANT]
    if (f.get('statut') or '') == 'Régularisé' and bloquants:
        res['refus'] = ("le statut « Régularisé » est refusé tant qu'un point bloquant subsiste : "
                        + ' / '.join(bloquants)
                        + " Levez-le, ou enregistrez avec le statut « À régulariser » (brouillon).")
        return res
    if lignes and not (f.get('maj_total') or '').strip():
        reg = fetchone("SELECT charges_reelles, archive FROM regularisations_charges WHERE id_reg = ?",
                       (f"REG-{annee}-{id_loc}",))
        if reg and reg['archive'] in (0, None):
            def _recup(liste):
                return sum(int(lg.get('quote_part_locataire') or 0) for lg in liste
                           if int(lg['recuperable'] if lg.get('recuperable') is not None else 1) == 1)
            stockees = [dict(r) for r in _lignes_stockees(f"REG-{annee}-{id_loc}")]
            supplement_ancien = int(reg['charges_reelles'] or 0) - _recup(stockees)
            supplement_nouveau = int(comp['total']) - _recup(lignes)
            if supplement_ancien != supplement_nouveau:
                ancien, nouveau = int(reg['charges_reelles'] or 0), int(comp['total'])
                res['refus'] = (f"le total recalculé passe de {montant_fr(ancien)} à {montant_fr(nouveau)} (une dépense, "
                                "la clé TEOM ou un point a changé depuis l'enregistrement). Cochez « Mettre à jour le "
                                f"total » pour l'enregistrer ; sinon l'ancien total ({montant_fr(ancien)}) est conservé.")
                res['extra'] = {'maj_total_propose': {'ancien': ancien, 'nouveau': nouveau}}
                return res

    montant_illisible = any(v.strip() and euros_to_cents_ou_none(v) is None
                            for nom in ('ligne_quote_part', 'ligne_montant_total_syndic') for v in f.getlist(nom))
    if (lignes and not (f.get('maj_total') or '').strip() and not montant_illisible and 1900 <= annee <= 2200):
        saisi = euros_to_cents_ou_none(f.get('charges_reelles'))
        total = int(comp['total'])
        if saisi is not None and saisi != total:
            res['refus'] = (f"Le total saisi ({montant_fr(saisi)}) ne correspond pas aux postes ({montant_fr(total)}). "
                            "Ajoutez un poste pour l'écart, ou gardez le total des postes.")
            res['brut'] = True
            corrigee = f.copy()
            corrigee['charges_reelles'] = f"{total / 100:.2f}"
            appelees = euros_to_cents_ou_none(f.get('charges_appelees')) or 0
            res['extra'] = {'saisie': corrigee, 'ecart_pre': cents_to_euros(total - appelees)}

    saisi, total = euros_to_cents_ou_none(f.get('charges_reelles')), int(comp['total'])
    if (not lignes and not montant_illisible and comp['detail'] and saisi is not None
            and not (f.get('garder_charges') or '').strip() and est_parti(id_loc)):
        reg = fetchone("SELECT charges_appelees, charges_reelles FROM regularisations_charges WHERE id_reg = ?", (f"REG-{annee}-{id_loc}",))
        appelees, loyers = euros_to_cents_ou_none(f.get('charges_appelees') or '0'), calcul_charges_appelees(id_loc, annee)
        avant, garder = reg and (reg['charges_appelees'] or 0, reg['charges_reelles'] or 0), None
        if avant and saisi == avant[1] != total and appelees not in (None, avant[0]):
            garder = saisi
            motif = (f"Le détail de ses charges donne maintenant {montant_fr(total)}, le dossier est enregistré à {montant_fr(saisi)}. "
                     "Cliquez sur « Reprendre ce total », puis enregistrez.")
        elif avant and appelees == avant[0] != loyers and saisi == total != avant[1]:
            garder = appelees
            motif = (f"Ses loyers donnent maintenant {montant_fr(loyers)} de provisions, le dossier est enregistré à "
                     f"{montant_fr(appelees)}. Tapez {montant_fr(loyers)} dans « Charges appelées », puis enregistrez.")
        if garder is not None:
            res['refus'] = (f"Dossier non enregistré. {motif} Si vous avez choisi l'ancien montant exprès, cochez "
                            f"« Garder {montant_fr(garder)} ».")
            res['brut'] = True
            res['extra'] = {'garder_charges_propose': garder}
    return res

def _lignes_stockees(id_reg):
    with get_db_context() as conn:
        return conn.execute("SELECT * FROM regularisation_lignes WHERE id_reg = ?", (id_reg,)).fetchall()
