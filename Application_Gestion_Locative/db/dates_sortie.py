"""Documentation retirée de la version publique."""
from datetime import date

from db.core import get_db_context
from db.fin_loyer import _iso, _ligne_lue, calcul_dernier_jour, fiche_du_depart, ligne_du_bail, motif_retenu
from services.refus_metier import RefusMetier

CONGES = (('date_conge_locataire', 'congé du locataire'), ('date_conge_bailleur', 'congé du bailleur'))

CHAMPS = (('date_entree_bail', "Date d'entrée"), ('date_expiration_bail', 'Fin du bail'),
          ('date_conge_locataire', 'Congé du locataire'), ('date_conge_bailleur', 'Congé du bailleur'))
RIEN_A_CORRIGER = "Les dates de cette fiche ne se contredisent pas : rien n'a été changé."
LOGEMENT_DEJA_VU = "Le logement ou les dates ont changé depuis l'affichage : relisez le bilan, rien n'a été changé."
SORTIE_RENVOYEE = ("Rien n'a été enregistré : cette page avait déjà été envoyée, avec une autre date de départ ou un autre préavis. "
                   "Rouvrez la page pour corriger.")

def _jour(iso):
    return f'{date.fromisoformat(iso):%d/%m/%Y}'

def _fiche(conn, id_locataire):
    return _ligne_lue(conn, 'SELECT * FROM locataires WHERE id_locataire = ?', (id_locataire,))

def _depart_enregistre(conn, id_locataire):
    """Documentation retirée de la version publique."""
    lu = _ligne_lue(conn, """SELECT date_fin AS jour FROM historique_occupation WHERE id_locataire = ? AND COALESCE(date_fin, '') != ''
                             ORDER BY id DESC LIMIT 1""", (id_locataire,))
    lu = lu or _ligne_lue(conn, """SELECT date_remise_cles AS jour FROM restitutions_dg WHERE id_locataire = ?
                                   AND COALESCE(date_remise_cles, '') != '' ORDER BY rowid DESC LIMIT 1""", (id_locataire,))
    return _iso(lu['jour']) if lu else ''

def _ancien_sejour(conn, id_locataire, conge, entree):
    """Documentation retirée de la version publique."""
    return _ligne_lue(conn, """SELECT 1 AS oui FROM historique_occupation WHERE id_locataire = ? AND substr(COALESCE(date_debut, ''), 1, 10) < ?
                               AND substr(date_fin, 1, 10) >= ? AND substr(date_fin, 1, 10) <= ? LIMIT 1""",
                      (id_locataire, entree, conge, entree)) is not None

def sortie_renvoyee_autrement(conn, loc, depart, motif, date_fin):
    """Documentation retirée de la version publique."""
    occupation = _ligne_lue(conn, """SELECT date_fin FROM historique_occupation WHERE id_locataire = ? AND id_bien = ? AND date_debut = ?
                                     ORDER BY id DESC LIMIT 1""",
                            (loc['id_locataire'], loc.get('id_bien_affecte'), loc.get('date_entree_bail', '')))
    if occupation and occupation['date_fin'] != depart:
        return True
    fiche = _fiche(conn, loc['id_locataire'])
    return motif is not None and (fiche['motif_fin_loyer'] or '', fiche['date_fin_loyer'] or '') != (motif, date_fin)

def contradiction(conn, fiche, depart):
    """Documentation retirée de la version publique."""
    entree, depart = _iso(fiche.get('date_entree_bail')), _iso(depart)
    if not entree:
        return ''
    if depart and depart < entree:
        return f"Le départ ({_jour(depart)}) est avant la date d'entrée ({_jour(entree)})."
    for champ, nom in CONGES:
        conge = _iso(fiche.get(champ))
        if conge and conge < entree and not _ancien_sejour(conn, fiche['id_locataire'], conge, entree):
            return (f"Le {nom} ({_jour(conge)}) est avant la date d'entrée ({_jour(entree)}), et aucun séjour précédent n'est "
                    "enregistré.")
    return ''

def refus_des_dates(id_locataire, depart=None, conn=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        with get_db_context() as lecture:
            return refus_des_dates(id_locataire, depart, lecture)
    fiche = _fiche(conn, id_locataire)
    if fiche is None:
        return ''
    sorti = fiche.get('statut_locataire') == 'Sorti'
    raison = contradiction(conn, fiche, depart or (_depart_enregistre(conn, id_locataire) if sorti else ''))
    if not raison:
        return ''
    terme = _iso(fiche.get('date_expiration_bail'))
    bail = f"la fin du bail ({_jour(terme)})" if terme else 'la fin du bail'
    if raison.startswith('Le départ'):
        autre = (" Si c'est le départ qui est faux, enregistrez la sortie à la bonne date ; si le locataire n'est jamais entré, au jour "
                 "d'entrée prévu.")
    else:
        autre = " Si ce congé date d'un séjour précédent, effacez-le."
    ou = 'ci-dessous' if sorti else 'sur la fiche du locataire'
    return f"{raison} Aucun solde n'est calculé. Corrigez la date fausse {ou}, et vérifiez aussi {bail}.{autre}"

def corriger_les_dates(conn, id_locataire, saisies, ip_source=''):
    """Documentation retirée de la version publique."""
    from db.deduction_loi import regime_loi_1989
    from db.gestion import contexte_bail_locataire
    from validators import valider_duree_bail
    fiche = _fiche(conn, id_locataire)
    depart = _depart_enregistre(conn, id_locataire)
    if fiche is None or fiche.get('statut_locataire') != 'Sorti' or not contradiction(conn, fiche, depart):
        raise RefusMetier(RIEN_A_CORRIGER)
    neuves = {}
    for champ, nom in CHAMPS:
        saisie = str(saisies.get(champ) or '').strip()
        neuves[champ] = _iso(saisie)
        if saisie and not neuves[champ]:
            raise RefusMetier(f'{nom} : date illisible. Rien n\'a été changé.')
    entree, terme = neuves['date_entree_bail'], neuves['date_expiration_bail']
    if not entree:
        raise RefusMetier("Indiquez la date d'entrée. Rien n'a été changé.")
    reste = contradiction(conn, dict(fiche, **neuves), depart)
    if reste:
        raise RefusMetier(f"{reste} Rien n'a été changé.")
    if terme and terme != fiche.get('fin_bail_a_la_sortie'):
        if terme <= entree:
            raise RefusMetier("La fin du bail doit être après la date d'entrée. Rien n'a été changé.")
        contexte = contexte_bail_locataire(fiche)
        durees = valider_duree_bail(entree, terme, regime_loi_1989(contexte['regime'], contexte['type_lot']))
        if durees:
            raise RefusMetier(f"{durees[0]} Rien n'a été changé.")
    conn.execute('UPDATE locataires SET date_entree_bail = ?, date_expiration_bail = ?, date_conge_locataire = ?, date_conge_bailleur = ?'
                 ' WHERE id_locataire = ?', (*neuves.values(), id_locataire))

    conn.execute('UPDATE historique_occupation SET date_debut = ? WHERE id_locataire = ? AND date_debut = ?',
                 (entree, id_locataire, fiche.get('date_entree_bail')))
    changes = [(nom, _iso(fiche.get(champ)), neuves[champ]) for champ, nom in CHAMPS if _iso(fiche.get(champ)) != neuves[champ]]
    _journaliser(conn, id_locataire, 'Dates corrigées après la sortie : ' + ', '.join(
        f"{nom} {_jour(avant) if avant else 'vide'} → {_jour(apres) if apres else 'vide'}" for nom, avant, apres in changes),
        '; '.join(f'{nom}={avant}' for nom, avant, _ in changes), '; '.join(f'{nom}={apres}' for nom, _, apres in changes), ip_source)
    return 'Dates corrigées. Le solde est recalculé : comparez-le à la restitution déjà enregistrée.'

def _decrire(ctx, autre):
    """Documentation retirée de la version publique."""
    mots = [f"« {ctx['regime']} »"] if ctx['regime'] != autre['regime'] else []
    if ctx['type_lot'] != autre['type_lot']:
        mots.append(f"« {ctx['type_lot'] or 'type non renseigné'} »")
    if ctx['zone_tendue'] != autre['zone_tendue']:
        mots.append(_zone(ctx))
    return ', '.join(mots)

def _zone(ctx):
    return 'en zone tendue' if ctx['zone_tendue'] else 'hors zone tendue'

def _tout_decrire(ctx):
    return f"« {ctx['regime']} », {ctx['type_lot'] or 'type non renseigné'}, {_zone(ctx)}"

def logement_du_depart(id_locataire, conn=None):
    """Documentation retirée de la version publique."""
    from db.gestion import contexte_bail_locataire
    if conn is None:
        with get_db_context() as lecture:
            return logement_du_depart(id_locataire, lecture)
    fiche = _fiche(conn, id_locataire)
    depart = _depart_enregistre(conn, id_locataire)
    brut = str((fiche or {}).get('logement_au_depart') or '')
    if brut.count('|') != 2 or fiche.get('statut_locataire') != 'Sorti' or not depart or contradiction(conn, fiche, depart):
        return None
    garde = contexte_bail_locataire(fiche)
    aujourd_hui = contexte_bail_locataire(dict(fiche, logement_au_depart=''))
    jour, jour_fiche = _dernier_jour(conn, fiche, garde, depart), _dernier_jour(conn, fiche, aujourd_hui, depart)
    return {'brut': brut, 'ctx': garde, 'ctx_fiche': aujourd_hui, 'alerte': jour != jour_fiche, 'jour': _jour(jour), 'jour_fiche': _jour(jour_fiche),
            'garde': _decrire(garde, aujourd_hui), 'fiche': _decrire(aujourd_hui, garde), 'tout': _tout_decrire(garde),
            'depart': depart, 'nom': fiche.get('identite_complete') or id_locataire}

def _dernier_jour(conn, fiche, ctx, depart):
    return calcul_dernier_jour(fiche_du_depart(fiche, depart, conn), ctx, depart, conn)[0]

def partis_au_logement_corrige(id_bien):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        partis = conn.execute("SELECT id_locataire FROM locataires WHERE id_bien_affecte = ? AND statut_locataire = 'Sorti'"
                              " AND logement_au_depart != '' AND COALESCE(archive, 0) = 0 ORDER BY id_locataire", (id_bien,)).fetchall()
        return [vu for vu in (logement_du_depart(parti[0], conn) for parti in partis) if vu and vu['alerte']]

def choix_du_logement(vu):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import REGIMES_LOCATION, TYPES_LOT
    connus = (vu['ctx'], vu['ctx_fiche'])
    return {'regimes': list(dict.fromkeys([*REGIMES_LOCATION, *(ctx['regime'] for ctx in connus)])),
            'types': list(dict.fromkeys([*TYPES_LOT, *(ctx['type_lot'] for ctx in connus)]))}

def ecrire_le_logement(conn, id_locataire, saisies, ip_source=''):
    """Documentation retirée de la version publique."""
    vu = logement_du_depart(id_locataire, conn)
    if not vu or saisies.get('garde') != vu['brut']:
        raise RefusMetier(LOGEMENT_DEJA_VU)
    permis = choix_du_logement(vu)
    regime, type_lot, zone = (str(saisies.get(champ) or '') for champ in ('regime', 'type_lot', 'zone'))
    if regime not in permis['regimes'] or type_lot not in permis['types'] or zone not in ('0', '1'):
        raise RefusMetier("Choisissez le régime, le type et la zone du logement au jour du départ. Rien n'a été changé.")
    brut = f'{regime}|{type_lot}|{zone}'
    if brut == vu['brut']:
        raise RefusMetier("Ce logement est déjà celui du solde : rien n'a été changé.")
    conn.execute('UPDATE locataires SET logement_au_depart = ? WHERE id_locataire = ?', (brut, id_locataire))
    fiche = _fiche(conn, id_locataire)
    ctx = dict(vu['ctx'], regime=regime, type_lot=type_lot, zone_tendue=zone == '1')
    jour = _jour(_dernier_jour(conn, fiche, ctx, vu['depart']))
    _journaliser(conn, id_locataire, f"Logement au départ corrigé : {vu['tout']} → {_tout_decrire(ctx)}",
                 f"{vu['brut']} ; dernier jour dû={vu['jour']}", f'{brut} ; dernier jour dû={jour}', ip_source)
    effet = 'comme avant' if jour == vu['jour'] else f"au lieu du {vu['jour']}"
    ligne = ligne_du_bail(regime, type_lot, zone == '1')
    motif = ' Le motif enregistré sur la fiche ne vaut pas pour ce logement : il ne compte pas.' if (
        fiche.get('motif_fin_loyer') and not motif_retenu(fiche, ligne)[0]) else ''
    return (f"Logement au départ : {_tout_decrire(ctx)}. Loyer dû jusqu'au {jour}, {effet}.{motif} "
            'Comparez le solde à la restitution déjà enregistrée.')

def _journaliser(conn, id_locataire, description, avant, apres, ip_source):
    conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, ip_source,"
                 " est_automatique) VALUES ('modification', 'locataire', ?, ?, ?, ?, ?, 0)",
                 (id_locataire, description, avant, apres, ip_source or ''))
