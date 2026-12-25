"""Documentation retirée de la version publique."""
import re
from datetime import date
from urllib.parse import urlencode

import modules
from db import ca3_deposees
from db import factures_reparties
from db import journal_clotures
from db import tva_exigibilite
from db.fiscal._commun import euros_fr

PREFIXE_CLE = 'tva_facture_tiers_verifiee:'
NATURE_TIERS = 'tiers'
NATURE_PERSONNE_EXPLOITANT = 'personne_exploitant'
FAMILLE_DEPENSE = 'depense'
FAMILLE_PART = 'part'

REFUS_SOCIETE = "Société non assujettie à la TVA : rien à vérifier."

_FORMAT_ISO =re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')

class FactureTiersRefus(ca3_deposees.TvaSaisieInvalide):
    """Documentation retirée de la version publique."""

def est_exploitant(conn, id_societe):
    """Documentation retirée de la version publique."""
    return journal_clotures.profil_entite(conn, id_societe) == 'exploitant'

def _societes_pour_mentions(conn):
    """Documentation retirée de la version publique."""
    societes = {}
    for ligne in conn.execute("SELECT id_societe, nom_societe, COALESCE(assujetti_tva, 0) AS assujetti_tva FROM societes"):
        societes[ligne['id_societe']] = {
            'nom_societe': ligne['nom_societe'],
            'assujetti_tva': 1 if tva_exigibilite.societe_concernee_tva(ligne, conn) else 0}
    return societes

def parts_marquees(conn, id_societe):
    """Documentation retirée de la version publique."""
    identifiants = [r[0] for r in conn.execute(
        "SELECT DISTINCT id_facture_repartie FROM depenses WHERE id_societe = ? AND COALESCE(archive, 0) = 0 "
        "AND id_facture_repartie IS NOT NULL AND id_facture_repartie != '' ORDER BY id_facture_repartie", (id_societe,))]
    if not identifiants:
        return {}
    societes = _societes_pour_mentions(conn)
    exploitant = est_exploitant(conn, id_societe)
    marquees = {}
    for id_facture in identifiants:
        facture = factures_reparties.lire_facture(conn, id_facture)
        if facture is None or facture['archive']:
            continue
        actives = [p for p in facture['parts'] if not p['archive']]
        _mention_facture, par_part = factures_reparties.mentions_tva(
            facture, societes,
            [{'cle': p['id_depense'], 'id_societe': p['id_societe'], 'montant': p['montant']} for p in actives])
        nature = NATURE_PERSONNE_EXPLOITANT if (exploitant and not facture['id_societe_nommee']) else NATURE_TIERS
        for part in actives:
            if part['id_societe'] == id_societe and part['id_depense'] in par_part:
                marquees[part['id_depense']] = {'id_facture': id_facture, 'mention': par_part[part['id_depense']],
                                                'nature': nature}
    return marquees

def _societe(conn, id_societe):
    return conn.execute("SELECT id_societe, nom_societe, COALESCE(assujetti_tva, 0) AS assujetti_tva, "
                        "COALESCE(archive, 0) AS archive FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()

def factures_tiers(conn, id_societe):
    """Documentation retirée de la version publique."""
    societe = _societe(conn, id_societe)
    if societe is None or not tva_exigibilite.societe_concernee_tva(societe, conn):
        return []
    lignes = []
    for r in conn.execute(
            "SELECT id_depense, date_depense, libelle, fournisseur, CAST(montant AS INTEGER) AS montant FROM depenses "
            "WHERE id_societe = ? AND COALESCE(archive, 0) = 0 AND facture_au_nom = 'tiers'", (id_societe,)):
        lignes.append({'id_depense': r['id_depense'], 'date_depense': r['date_depense'], 'libelle': r['libelle'],
                       'fournisseur': r['fournisseur'], 'montant': r['montant'], 'famille': FAMILLE_DEPENSE,
                       'nature': NATURE_TIERS, 'id_facture': None, 'mention': None})
    parts = parts_marquees(conn, id_societe)
    for id_depense, part in parts.items():
        r = conn.execute("SELECT id_depense, date_depense, libelle, fournisseur, CAST(montant AS INTEGER) AS montant "
                         "FROM depenses WHERE id_depense = ?", (id_depense,)).fetchone()
        lignes.append({'id_depense': r['id_depense'], 'date_depense': r['date_depense'], 'libelle': r['libelle'],
                       'fournisseur': r['fournisseur'], 'montant': r['montant'], 'famille': FAMILLE_PART,
                       'nature': part['nature'], 'id_facture': part['id_facture'], 'mention': part['mention']})
    for ligne in lignes:
        ligne['verifiee_le'] = verifiee_le(conn, id_societe, ligne['id_depense'])
    lignes.sort(key=lambda ligne: (ligne['date_depense'] or '', ligne['id_depense']))
    return lignes

def verifiee_le(conn, id_societe, id_depense):
    """Documentation retirée de la version publique."""
    if not id_societe or not id_depense:
        return None
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?",
                         (PREFIXE_CLE + str(id_depense), str(id_societe))).fetchone()
    valeur = str(ligne[0] or '') if ligne else ''
    if not _FORMAT_ISO.fullmatch(valeur):
        return None
    try:
        return valeur if date.fromisoformat(valeur).isoformat() == valeur else None
    except ValueError:
        return None

def _refuser(message):
    raise FactureTiersRefus(message)

def verifier(conn, id_societe, id_depense, jour):
    """Documentation retirée de la version publique."""
    societe = _societe(conn, id_societe)

    if societe is None or societe['archive'] or not tva_exigibilite.societe_concernee_tva(societe, conn):
        _refuser(REFUS_SOCIETE)
    depense =conn.execute("SELECT id_societe, COALESCE(archive, 0) AS archive, facture_au_nom, id_facture_repartie "
                           "FROM depenses WHERE id_depense = ?", (id_depense,)).fetchone()
    if depense is None or depense['id_societe'] != id_societe:
        _refuser("Cette dépense n'appartient pas à cette société : rouvrez la liste.")
    if depense['archive']:
        _refuser("Cette dépense est archivée : rien à vérifier.")
    if (depense['id_facture_repartie'] or '').strip():
        facture = factures_reparties.lire_facture(conn, depense['id_facture_repartie'])
        if facture is None or facture['archive']:
            _refuser("Cette facture répartie est annulée : rien à vérifier.")
        if id_depense not in parts_marquees(conn, id_societe):
            _refuser("Cette part de facture répartie n'est pas marquée « TVA non récupérable » : rien à vérifier.")
    elif depense['facture_au_nom'] != 'tiers':
        _refuser("Cette dépense n'est plus indiquée « facture au nom d'un tiers » : rien à vérifier.")
    if verifiee_le(conn, id_societe, id_depense):
        _refuser("Cette facture est déjà vérifiée.")
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
                 (PREFIXE_CLE + str(id_depense), jour, id_societe))
    ca3_deposees.journaliser(conn, 'tva_facture_tiers_verifiee', 'depense', id_societe, id_depense,
                             "TVA d'une facture au nom d'un tiers : vérifiée", apres={'verifiee_le': jour})

def annuler_verification(conn, id_societe, id_depense):
    """Documentation retirée de la version publique."""
    societe = _societe(conn, id_societe)
    if societe is not None and societe['archive']:
        _refuser(REFUS_SOCIETE)
    if not verifiee_le(conn, id_societe, id_depense):
        _refuser("Cette facture n'est pas vérifiée : rien à annuler.")
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, '', ?)",
                 (PREFIXE_CLE + str(id_depense), id_societe))
    ca3_deposees.journaliser(conn, 'tva_facture_tiers_verification_annulee', 'depense', id_societe, id_depense,
                             "TVA d'une facture au nom d'un tiers : vérification annulée", apres={'verifiee_le': ''})

def alertes_factures_tiers(conn, id_societe=None):
    """Documentation retirée de la version publique."""
    if not modules.module_actif('tva'):
        return []
    requete = ("SELECT id_societe, nom_societe, COALESCE(assujetti_tva, 0) AS assujetti_tva FROM societes "
               "WHERE COALESCE(archive, 0) = 0")
    parametres = ()
    if id_societe:
        requete += " AND id_societe = ?"
        parametres = (id_societe,)
    alertes = []
    for societe in conn.execute(requete + " ORDER BY nom_societe, id_societe", parametres).fetchall():
        if not tva_exigibilite.societe_concernee_tva(societe, conn):
            continue
        a_verifier = [ligne for ligne in factures_tiers(conn, societe['id_societe']) if not ligne['verifiee_le']]
        if not a_verifier:
            continue

        montants = [ligne['montant'] for ligne in a_verifier if ligne['montant'] is not None]
        sans_montant = len(a_verifier) - len(montants)
        total = sum(montants)
        reserve = (" (hors %d montant(s) non renseigné(s))" % sans_montant) if sans_montant else ''
        alertes.append({
            'id_societe': societe['id_societe'], 'nom_societe': societe['nom_societe'] or societe['id_societe'],
            'nombre': len(a_verifier), 'montant': total, 'severite': 'avertissement',
            'message': ("TVA d'une facture au nom d'un tiers : %d dépense(s) à vérifier (%s TTC)%s. Vérifiez qu'elle n'a pas "
                        "été déduite à tort sur une CA3 (R-001)." % (len(a_verifier), euros_fr(total), reserve)),
            'lien': '/tva/tiers?' + urlencode({'societe': societe['id_societe']})})
    return alertes
