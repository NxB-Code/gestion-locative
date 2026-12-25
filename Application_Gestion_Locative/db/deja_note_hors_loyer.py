"""Documentation retirée de la version publique."""
from itertools import combinations

from db.frais_avances import MOYEN_DEPOT
from db.rapprochement_loyers import (_date_fr, _de, _ecart_en_mois, _euros, _proximite, _saisis_ailleurs, comptes_des_paiements,
                                     libelle_mois, locataire_du_compte, recette_d_une_autre_annee)
from db.ventilation_loyers import appel_propre_flux, mois_dans_le_compte

_MOYENS_HORS_BANQUE = ('Espèces', MOYEN_DEPOT)
_PAIEMENTS_AU_PLUS = 8

PAYES_A_PART = " S'ils ont été payés à part, reliez-les d'abord à leur propre ligne du relevé."

_SQL_NOTES = (
    "SELECT 'regul' AS genre, p.id_reg AS dossier, r.annee, '' AS nature, p.montant, p.date_paiement, r.id_locataire, "
    "b.id_societe, '' AS depuis FROM regularisation_paiements p JOIN regularisations_charges r ON r.id_reg = p.id_reg "
    "JOIN locataires l ON l.id_locataire = r.id_locataire JOIN biens b ON b.id_bien = l.id_bien_affecte "
    "WHERE p.date_annulation = '' AND p.sens = 'recu' AND COALESCE(p.id_ligne_bancaire, '') = '' "
    "AND COALESCE(p.moyen, '') NOT IN (?, ?) "
    "UNION ALL SELECT 'frais', f.id_depense, 0, f.nature, d.montant, f.date_paiement, f.id_locataire, d.id_societe, "
    "d.date_depense FROM frais_avances f JOIN depenses d ON d.id_depense = f.id_depense "
    "WHERE f.date_annulation = '' AND f.date_paiement <> '' AND COALESCE(f.id_ligne_bancaire, '') = '' "
    "AND COALESCE(f.moyen, '') NOT IN (?, ?) ORDER BY 6, 2")

def _paiements_notes(conn):
    """Documentation retirée de la version publique."""
    notes = {}
    for rang in conn.execute(_SQL_NOTES, _MOYENS_HORS_BANQUE * 2).fetchall():
        notes.setdefault(rang['id_locataire'], []).append(dict(rang))
    return notes

def _loyers_vises(fiche, loyers, id_choisi, jour):
    """Documentation retirée de la version publique."""
    vises = [dict(l, appel=appel_propre_flux(l), encaisse=int(l['total_encaisse_reel'] or 0), relie=int(l['rapproche'] or 0) == 1)
             for l in loyers if mois_dans_le_compte(l['mois_facturation'], fiche['mois_reprise'])
             and (l['id_transaction'] == id_choisi or _ecart_en_mois(jour[:7], l['mois_facturation']) in (0, 1))]
    return sorted((l for l in vises if l['appel'] > 0), key=lambda l: (l['relie'], l['id_transaction'] != id_choisi))

def _plusieurs_loyers_dus(fiche, loyers, montant, id_choisi, proches):
    """Documentation retirée de la version publique."""
    notes = {sum(n['montant'] for n in groupe) for taille in range(1, len(proches) + 1) for groupe in combinations(proches, taille)}
    suite = []
    for loyer in loyers:
        mois, encaisse = loyer['mois_facturation'], int(loyer['total_encaisse_reel'] or 0)
        reste = appel_propre_flux(loyer) - encaisse
        if reste <= 0 or int(loyer['rapproche'] or 0) == 1 or not mois_dans_le_compte(mois, fiche['mois_reprise']):
            suite = []
            continue
        if encaisse or (suite and _ecart_en_mois(suite[-1][1], mois) != 1):
            suite = []
        suite.append((loyer['id_transaction'], mois, reste))
        for debut in range(len(suite) - 1):
            groupe = suite[debut:]
            if sum(du for _, _, du in groupe) == montant and (not id_choisi or any(idt == id_choisi for idt, _, _ in groupe)):
                return not any(du in notes for _, _, du in groupe)
    return False

def _deja_en_deux(vises, proches, montant, jour):
    """Documentation retirée de la version publique."""
    du_jour = [n['montant'] for n in proches if str(n['date_paiement'])[:10] == jour]
    return any(l['encaisse'] > 0 and not l['relie'] and l['encaisse'] + sum(groupe) == montant for l in vises
               for taille in range(1, len(du_jour) + 1) for groupe in combinations(du_jour, taille))

def _phrase(conn, montant, jour, id_societe, notes, fiche, loyers, id_choisi=None):
    """Documentation retirée de la version publique."""
    proches = [n for n in notes if n['id_societe'] == id_societe and 0 < int(n['montant'] or 0) < montant
               and str(n['depuis'])[:10] <= jour and _proximite([n], jour) != 'loin'][:_PAIEMENTS_AU_PLUS]
    if not proches:
        return ''
    vises = _loyers_vises(fiche, loyers, id_choisi, jour)
    if (any(montant in (l['appel'], l['appel'] - l['encaisse']) and not l['relie'] for l in vises)
            and not _deja_en_deux(vises, proches, montant, jour)):
        return ''
    loyer_note = False
    for taille in range(1, len(proches) + 1):
        for groupe in combinations(proches, taille):
            somme = sum(n['montant'] for n in groupe)
            part = montant - somme
            for loyer in vises:
                en_partie = 0 < loyer['encaisse'] < loyer['appel']
                deja_la = en_partie and not loyer['relie'] and part == loyer['encaisse']
                loyer_note = loyer_note or deja_la
                if part == loyer['appel'] or (en_partie and not deja_la and part == loyer['appel'] - loyer['encaisse']):
                    trop_note = next((l for l in vises if not l['relie'] and l['encaisse'] == l['appel'] + somme), None)
                    return (_constat(groupe, somme) + _geste(conn, groupe, trop_note or loyer, part, jour, bool(trop_note))
                            + PAYES_A_PART)
    if not (id_choisi or loyer_note) or _plusieurs_loyers_dus(fiche, loyers, montant, id_choisi, proches):
        return ''
    if _saisis_ailleurs(conn, fiche, loyers, comptes_des_paiements(conn, proches[0]['id_locataire'])[0], montant, jour):
        return ''
    return (_constat(proches, sum(n['montant'] for n in proches))
            + "S'ils ont été payés à part, reliez-les d'abord à leur propre ligne du relevé ; si elle n'y est pas encore, notez ce "
            "virement entier sur le loyer dans « Détail paiements », puis recommencez. S'ils sont dans ce virement, ne reliez pas "
            f"cette ligne : notez à la main ce qu'il paie d'autre, à la date de la banque ; le tout doit faire {_euros(montant)}.")

def _constat(groupe, somme):
    if len({n['dossier'] for n in groupe}) == 1:
        sur = (f"sur sa régularisation de {groupe[0]['annee']}" if groupe[0]['genre'] == 'regul'
               else f"pour le frais avancé « {groupe[0]['nature']} »")
        return f'{_euros(somme)} sont déjà notés payés {sur}. '
    detail = ', '.join((f"régularisation de {n['annee']}" if n['genre'] == 'regul' else f"frais avancé « {n['nature']} »")
                       + f" ({_euros(n['montant'])})" for n in groupe)
    return f'{_euros(somme)} sont déjà notés payés : {detail}. '

def _geste(conn, groupe, loyer, part, jour, trop_note):
    """Documentation retirée de la version publique."""
    mois = _de(libelle_mois(loyer['mois_facturation']))
    if loyer['relie']:
        return (f"Le loyer {mois} est déjà relié à la banque : créez d'abord le loyer que ce virement paie, puis "
                "recommencez.")
    debut = f"Remettez d'abord le loyer {mois} à {_euros(loyer['appel'])} dans « Détail paiements ». " if trop_note else ''
    if _partageable(conn, groupe, loyer, part, jour):
        ce_paiement = 'ce paiement' if len(groupe) == 1 else 'ces paiements'
        if groupe[0]['genre'] == 'regul':
            return (debut + f"{'Puis retirez' if trop_note else 'Retirez'} {ce_paiement}, et cliquez sur « Régularisation » sur "
                    "cette ligne pour partager le virement.")
        pages = 'la page de ce frais' if len(groupe) == 1 else 'la page de chaque frais'
        return (debut + f"{'Puis, sur' if trop_note else 'Sur'} {pages}, cliquez sur « Annuler ce paiement », et cliquez sur "
                "« Frais avancé » sur cette ligne pour partager le virement.")
    if trop_note or loyer['encaisse'] >= loyer['appel']:
        return debut + 'Ne reliez pas cette ligne : le loyer est noté à part.'
    return f'Ne reliez pas cette ligne : notez seulement {_euros(part)} sur le loyer {mois}, à la date de la banque.'

def _partageable(conn, groupe, loyer, part, jour):
    """Documentation retirée de la version publique."""
    if part != loyer['appel'] or _ecart_en_mois(jour[:7], loyer['mois_facturation']) not in (0, 1):
        return False
    genres = {n['genre'] for n in groupe}
    if genres == {'regul'}:
        from db.regularisation_paiements import dossier_et_refus, reste_a_payer
        dossiers = {n['dossier'] for n in groupe}
        if len(dossiers) > 1 or int(jour[:4]) < int(groupe[0]['annee'] or 0):
            return False
        (dossier,) = dossiers
        return reste_a_payer(dossier, conn=conn)['reste'] == 0 and not dossier_et_refus(conn, dossier)[1]
    if genres != {'frais'}:
        return False
    return len(groupe) == 1 or not conn.execute(
        "SELECT 1 FROM frais_avances f JOIN depenses d ON d.id_depense = f.id_depense WHERE f.id_locataire = ? "
        "AND d.id_societe = ? AND f.date_annulation = '' AND f.date_paiement = '' AND substr(d.date_depense, 1, 10) <= ? LIMIT 1",
        (groupe[0]['id_locataire'], groupe[0]['id_societe'], jour)).fetchone()

def phrase_du_loyer(conn, loyer, montant, jour, fiche=None, loyers=None):
    """Documentation retirée de la version publique."""
    notes = _paiements_notes(conn).get(loyer['id_locataire'])
    if not notes:
        return ''
    if fiche is None:
        fiche, loyers = locataire_du_compte(conn, loyer['id_locataire'])
    return _phrase(conn, montant, jour, loyer['id_societe'], notes, fiche, loyers, loyer['id_transaction'])

def phrases_des_lignes(conn, lignes, liens):
    """Documentation retirée de la version publique."""
    libres = [l for l in lignes if (l['montant'] or 0) > 0 and not str(l['statut'] or '').startswith('Rapproché')
              and not liens.get(l['id_ligne'])]
    notes = _paiements_notes(conn) if libres else {}
    comptes, phrases = {}, {}
    for ligne in libres:
        jour, societe = str(ligne['date_operation'] or '')[:10], str(ligne['id_societe'] or '').strip()
        for id_locataire, les_siens in notes.items():
            if id_locataire not in comptes:
                comptes[id_locataire] = locataire_du_compte(conn, id_locataire)
            phrase = _phrase(conn, ligne['montant'], jour, societe, les_siens, *comptes[id_locataire])
            if phrase:

                phrases[ligne['id_ligne']] = f"{comptes[id_locataire][0]['identite_complete']} : {phrase}"
                break
    return phrases

def refus_de_relier_seul(conn, loyer, montant, date_banque):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import date_iso_canonique
    autre_annee = recette_d_une_autre_annee(loyer, montant, date_banque) if loyer['paye'] else ''
    if autre_annee:
        return autre_annee
    jour = date_iso_canonique(date_banque)
    societe = conn.execute("SELECT b.id_societe FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte "
                           "WHERE l.id_locataire = ?", (loyer['id_locataire'],)).fetchone()['id_societe']
    phrase = phrase_du_loyer(conn, dict(loyer, id_societe=societe), montant, jour)
    return f"Ligne bancaire du {_date_fr(jour)} ({_euros(montant)}) NON rapprochée. {loyer['nom']} : {phrase}" if phrase else ''
