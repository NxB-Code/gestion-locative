"""Documentation retirée de la version publique."""
import json

from db import regularisation_paiements as paie
from db.copro_lectures import SQL_LIGNES_DU_SYNDIC
from db.core import fetchone, get_db_context
from db.rapprochement_loyers import (_date_fr, _de, _ecart_en_mois, _proximite, libelle_mois, mots_du_nom,
                                     note_bien_avant_la_banque, propositions_du_loyer)
from db.ventilation_loyers import mois_dans_le_compte, sql_appel_propre
from services.refus_metier import RefusMetier

REFUS_PAS_PROPOSE = "Cette ligne de la banque ne peut pas payer cette régularisation. Rien n'a été modifié."
DEPOT = 'depot'
_JOURS_AUTOUR_DU_DEPOT = 31

_SQL_DOSSIERS = (
    "SELECT r.id_reg, r.annee, r.id_locataire, l.identite_complete AS nom, b.id_societe, NULL AS ligne_prise "
    "FROM regularisations_charges r JOIN locataires l ON l.id_locataire = r.id_locataire "
    "JOIN biens b ON b.id_bien = l.id_bien_affecte "
    "WHERE r.statut = 'Régularisé' AND (r.archive = 0 OR r.archive IS NULL) "
    "UNION ALL SELECT NULL, NULL, NULL, NULL, NULL, id_releve_bancaire FROM (" + SQL_LIGNES_DU_SYNDIC + ")")

def _libre_pour(liens, id_reg):
    """Documentation retirée de la version publique."""
    return all(lien['genre'] == 'rapprochement' and lien.get('type_origine') == 'regularisation' and lien['id'] == id_reg
               for lien in liens)

def _dit_la_regularisation(libelle, nom):
    """Documentation retirée de la version publique."""
    from db.operations import _normaliser_texte
    texte = _normaliser_texte(libelle)
    return mots_du_nom(texte, nom, _normaliser_texte) if 'regul' in texte else ''

_SQL_LOYERS_ET_DEPOTS = (
    "SELECT f.id_locataire, f.id_transaction, f.mois_facturation AS jour, " + sql_appel_propre('f') + " AS centimes, "
    "l.mois_reprise, COALESCE(f.total_encaisse_reel, 0) AS encaisse "
    "FROM flux_financiers f JOIN locataires l ON l.id_locataire = f.id_locataire "
    "WHERE f.archive = 0 AND COALESCE(f.rapproche, 0) = 0 AND f.id_locataire IN (SELECT value FROM json_each(?)) "
    "UNION ALL SELECT r.id_locataire, NULL, r.date_restitution, r.montant_restitue, NULL, NULL FROM restitutions_dg r "
    "JOIN locataires l ON l.id_locataire = r.id_locataire WHERE l.statut_locataire = 'Sorti' AND r.statut = 'Restitué' "
    "AND r.rowid = (SELECT MAX(rowid) FROM restitutions_dg WHERE id_locataire = r.id_locataire) "
    "AND r.id_locataire IN (SELECT value FROM json_each(?)) ORDER BY 1, 3, 2")

def _loyers_et_depots(conn, dossiers, restes):
    """Documentation retirée de la version publique."""
    doivent = sorted({d['id_locataire'] for d in dossiers if restes[d['id_reg']]['reste'] > 0})
    a_rendre = sorted({d['id_locataire'] for d in dossiers if restes[d['id_reg']]['reste'] < 0})
    loyers, depots = {}, {}
    if not doivent and not a_rendre:
        return loyers, depots
    for r in conn.execute(_SQL_LOYERS_ET_DEPOTS, (json.dumps(doivent), json.dumps(a_rendre))).fetchall():
        if r['id_transaction'] is None:
            depots[r['id_locataire']] = (str(r['jour'] or '')[:10], int(r['centimes'] or 0))
        elif mois_dans_le_compte(r['jour'], r['mois_reprise']):
            loyers.setdefault(r['id_locataire'], []).append(dict(r))
    return loyers, depots

def _partages(d, reste, ligne, montant, jour, loyers, depots):
    """Documentation retirée de la version publique."""
    part = abs(reste)
    base = dict(d, reste=reste, part=part, autre=montant - part)
    if reste > 0:
        return [dict(base, partage=f['id_transaction'], mois=f['jour'], paye=f['encaisse'] >= f['centimes'])
                for f in loyers.get(d['id_locataire'], [])
                if f['centimes'] == montant - part and _ecart_en_mois(jour[:7], f['jour']) in (0, 1)]
    rendu = depots.get(d['id_locataire'])
    if not rendu or rendu[1] <= 0 or rendu[1] != montant - part:
        return []
    return [dict(base, partage=DEPOT)] if _proximite([{'date_paiement': rendu[0]}], jour) != 'loin' else []

def _candidats(conn, lignes, liens):
    """Documentation retirée de la version publique."""
    libres = [ligne for ligne in lignes
              if ligne['montant'] and not str(ligne['statut'] or '').startswith('Rapproché')]
    if not libres:
        return {}
    rangs = [dict(r) for r in conn.execute(_SQL_DOSSIERS).fetchall()]
    dossiers = [d for d in rangs if d['id_reg']]
    if not dossiers:
        return {}
    prises = {d['ligne_prise'] for d in rangs if d['ligne_prise']}
    restes = paie.restes_a_payer([d['id_reg'] for d in dossiers], conn)
    loyers, depots = _loyers_et_depots(conn, dossiers, restes)
    trouves = {}
    for ligne in libres:
        id_ligne, societe = ligne['id_ligne'], str(ligne['id_societe'] or '').strip()
        if id_ligne in prises or not societe:
            continue
        montant, jour = abs(ligne['montant']), str(ligne['date_operation'] or '')[:10]
        an = int(jour[:4]) if jour[:4].isdigit() else 0
        sens = 'recu' if ligne['montant'] > 0 else 'rendu'
        lot = {'noter': [], 'relier': [], 'autre_annee': [], 'partager': []}
        for d in dossiers:
            if d['id_societe'] != societe or not _libre_pour(liens.get(id_ligne, []), d['id_reg']):
                continue
            lu = restes[d['id_reg']]
            reste = lu['reste']
            if reste and (reste > 0) == (ligne['montant'] > 0) and an >= int(d['annee'] or 0) and montant <= abs(reste):
                nomme = _dit_la_regularisation(ligne['libelle'], d['nom'])
                if montant == abs(reste) or nomme:
                    lot['noter'].append(dict(d, reste=reste, apres=abs(reste) - montant, nomme=nomme))
            if reste and (reste > 0) == (ligne['montant'] > 0) and an >= int(d['annee'] or 0) and montant > abs(reste):
                lot['partager'] += _partages(d, reste, ligne, montant, jour, loyers, depots)
            for p in lu['paiements']:
                if p['sens'] != sens or p['montant'] != montant or p['id_ligne_bancaire']:
                    continue
                if note_bien_avant_la_banque([(p['montant'], p['date_paiement'])], montant, jour):
                    continue
                proximite = _proximite([p], jour)
                if proximite != 'loin':
                    lot['relier' if proximite == 'ok' else 'autre_annee'].append(
                        dict(d, reste=reste, id_paiement=p['id'], date_paiement=p['date_paiement']))
        if any(c['nomme'] == 'exact' for c in lot['noter']):
            lot['noter'] = [c for c in lot['noter'] if not c['apres'] or c['nomme'] == 'exact']
        if any(lot.values()):
            trouves[id_ligne] = lot
    return trouves

def _refus(conn, candidat, centimes, lus):
    """Documentation retirée de la version publique."""
    id_reg = candidat['id_reg']
    if id_reg not in lus:
        reg, refus = paie.dossier_et_refus(conn, id_reg)
        plafond, deja = (None, '') if refus else paie.limite_du_depot(reg['id_locataire'], reg['annee'], candidat['reste'])
        lus[id_reg] = (refus, plafond, deja)
    refus, plafond, deja = lus[id_reg]
    if refus:
        return refus
    return deja if plafond is not None and centimes > plafond else ''

def propositions_de_regularisation(conn, lignes, liens):
    """Documentation retirée de la version publique."""
    trouves, lus = _candidats(conn, lignes, liens), {}
    montants = {ligne['id_ligne']: abs(ligne['montant'] or 0) for ligne in lignes}
    for id_ligne, lot in list(trouves.items()):
        lot['noter'] = [c for c in lot['noter'] if not _refus(conn, c, montants[id_ligne], lus)]
        lot['partager'] = [c for c in lot['partager'] if not _refus(conn, c, c['part'], lus)]
        if not any(lot.values()):
            del trouves[id_ligne]
    return trouves

def _ligne_et_candidats(conn, id_ligne):
    from db.pieces_operations import liens_ligne_releve
    rang = conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne = ?", (id_ligne,)).fetchone()
    vide = {'noter': [], 'relier': [], 'autre_annee': [], 'partager': []}
    if rang is None:
        return None, vide
    ligne = dict(rang)
    return ligne, _candidats(conn, [ligne], {id_ligne: liens_ligne_releve(id_ligne, conn)}).get(id_ligne, vide)

def _rapprocher(conn, id_ligne):
    conn.execute("UPDATE releve_bancaire SET statut = 'Rapproché', score_confiance = NULL WHERE id_ligne = ?", (id_ligne,))

def noter_depuis_la_banque(id_ligne, id_reg, reste_affiche, adresse_ip=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        ligne, lot = _ligne_et_candidats(conn, id_ligne)
        if not any(c['id_reg'] == id_reg for c in lot['noter']):
            raise RefusMetier(REFUS_PAS_PROPOSE)
        _inscrire(conn, ligne, id_reg, reste_affiche, abs(ligne['montant']), adresse_ip)
        _rapprocher(conn, id_ligne)

def _inscrire(conn, ligne, id_reg, reste_affiche, centimes, adresse_ip):
    """Documentation retirée de la version publique."""
    jour = str(ligne['date_operation'] or '')[:10]

    def lire_le_reste(annee):
        if not jour[:4].isdigit() or int(jour[:4]) < annee:
            raise RefusMetier("La date du paiement est avant l'année de la régularisation.")
        return jour, 'Virement', ''

    paie.inscrire_paiement(conn, id_reg, reste_affiche, lambda: centimes, lire_le_reste, adresse_ip,
                           id_ligne=ligne['id_ligne'])

def partages_de_la_page(conn, id_ligne, candidats):
    """Documentation retirée de la version publique."""
    from db.virement_et_sommes_dues import avis_avant_partage
    montres, autre_offert = [], set()
    dus = {c['id_reg'] for c in candidats if c['partage'] != DEPOT and not c['paye']}
    for c in candidats:
        if c['partage'] == DEPOT:
            montres.append(dict(c, choix='', note='', refus=''))
            continue
        nom_du_mois = libelle_mois(c['mois'])
        decision = propositions_du_loyer(conn, id_ligne, c['partage'], c['part'])
        if 'refus' in decision:
            montres.append(dict(c, choix='', note='', refus=decision['refus'], nom_du_mois=nom_du_mois))
            continue
        for proposition in decision['propositions']:
            choix, notes = proposition['choix'], []
            if choix == 'autre' and (c['id_reg'] in autre_offert or (c['paye'] and c['id_reg'] in dus)):
                continue
            if choix == 'deja_saisi':
                dates = ', '.join(_date_fr(p['date']) for p in proposition['paiements_saisis'])
                notes.append(f'loyer déjà noté le {dates}')
            else:
                autre_offert.add(c['id_reg'])
                if [r['mois'] for r in proposition['repartition']] != [c['mois']]:
                    imputes = ', '.join(r['libelle'] for r in proposition['repartition'])
                    notes.append(f"le loyer ira d'abord à la dette la plus ancienne : {imputes}")
            avis = avis_avant_partage(conn, id_ligne, c['id_locataire'], c['autre']) if choix == 'autre' else ''
            montres.append(dict(c, choix=choix, note=' ; '.join(notes), refus='', nom_du_mois=nom_du_mois, avis=avis,
                                en_dernier=bool(proposition.get('note_avance'))))
    return sorted(montres, key=lambda m: m.get('en_dernier', False))

def partager_depuis_la_banque(id_ligne, id_reg, partage, reste_affiche, choix='', adresse_ip=''):
    """Documentation retirée de la version publique."""
    try:
        part = abs(int(reste_affiche))
    except ValueError:
        part = 0
    if not part:
        raise RefusMetier(REFUS_PAS_PROPOSE)

    def ecrire(conn):
        ligne, lot = _ligne_et_candidats(conn, id_ligne)
        propose = any(c['id_reg'] == id_reg and c['partage'] == partage for c in lot['partager'])
        if ligne is None:
            raise RefusMetier(REFUS_PAS_PROPOSE)
        _inscrire(conn, ligne, id_reg, reste_affiche, part, adresse_ip)
        if not propose:
            raise RefusMetier(REFUS_PAS_PROPOSE)

    if partage != DEPOT:
        from db.loyers import rapprocher_ligne_bancaire_manuellement
        return rapprocher_ligne_bancaire_manuellement(id_ligne, partage, choix, part, ecrire), part
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        ecrire(conn)
        _rapprocher(conn, id_ligne)
    return None, part

def relier_a_la_banque(id_ligne, id_paiement, adresse_ip=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        _ligne, lot = _ligne_et_candidats(conn, id_ligne)
        choisi = next((c for c in lot['relier'] if str(c['id_paiement']) == str(id_paiement)), None)
        if choisi is None:
            raise RefusMetier("Ce paiement ne peut pas être relié à cette ligne. Rien n'a été modifié.")
        conn.execute("UPDATE regularisation_paiements SET id_ligne_bancaire = ? WHERE id = ?", (id_ligne, choisi['id_paiement']))
        _rapprocher(conn, id_ligne)
        paie._journal(conn, 'RELIER_PAIEMENT', choisi, "Paiement de régularisation déjà noté, relié à la banque.",
                      "id_ligne_bancaire=", f"id_ligne_bancaire={id_ligne}", adresse_ip)

def noter_avant_validation(id_reg, id_rapprochement, adresse_ip=''):
    """Documentation retirée de la version publique."""
    rapprochement = fetchone("SELECT type_flux, id_flux FROM rapprochements WHERE id_rapprochement = ? AND id_origine = ?",
                             (id_rapprochement, id_reg))
    if not rapprochement or rapprochement['type_flux'] != 'releve_bancaire':
        return False
    with get_db_context() as conn:
        ligne, lot = _ligne_et_candidats(conn, rapprochement['id_flux'])
    if ligne is None or ligne['montant'] <= 0 or not any(c['id_reg'] == id_reg for c in lot['noter']):
        return False
    noter_depuis_la_banque(ligne['id_ligne'], id_reg, None, adresse_ip)
    return True

def lignes_a_noter(id_reg, rapprochements):
    """Documentation retirée de la version publique."""
    ids = [r['id_flux'] for r in rapprochements if r['type_flux'] == 'releve_bancaire']
    if not ids:
        return {}
    a_noter = {}
    with get_db_context() as conn:
        for id_ligne in ids:
            from db.pieces_operations import liens_ligne_releve
            rang = conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne = ?", (id_ligne,)).fetchone()
            if rang is None:
                continue
            liens = {id_ligne: liens_ligne_releve(id_ligne, conn)}
            lot = propositions_de_regularisation(conn, [dict(rang)], liens).get(id_ligne)
            for candidat in (lot['noter'] if lot else []):
                if candidat['id_reg'] == id_reg:
                    a_noter[id_ligne] = candidat['reste']
    return a_noter

def loyers_du_meme_montant(candidats, centimes):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_chaine_locataire
    trouves = []
    for id_locataire, nom in {(c['id_locataire'], c['nom']) for c in candidats}:
        trouves += [{'nom': nom, 'mois': libelle_mois(m.mois)} for m in ventiler_chaine_locataire(id_locataire).mois
                    if m.reste_loyer == centimes]
    return trouves
