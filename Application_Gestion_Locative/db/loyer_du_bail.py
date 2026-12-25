"""Documentation retirée de la version publique."""
import json
import logging
import re
import sqlite3
from datetime import date

from services.refus_metier import RefusMetier

INDICE_RENOUVELLEMENT = 'Renouvellement'
_MONTANTS_FICHE = ('loyer_hc_bail', 'loyer_hc_indexe', 'charges_bail', 'charges_actuelles')
_NON_RENSEIGNEE = 'non renseignée'
_PHRASE = re.compile(
    r"Charges mensuelles : (\d+),(\d\d) € avant le renouvellement, (\d+),(\d\d) € après\. "
    r"Fin du bail précédent : (\d\d/\d\d/\d{4}|" + _NON_RENSEIGNEE + r")\.")

def _euros(centimes):
    return f"{centimes // 100},{centimes % 100:02d} €"

def phrase_des_charges(avant, apres, fin_avant):
    """Documentation retirée de la version publique."""
    fin = fin_avant.strftime('%d/%m/%Y') if fin_avant else _NON_RENSEIGNEE
    return (f"Charges mensuelles : {_euros(avant)} avant le renouvellement, {_euros(apres)} après. "
            f"Fin du bail précédent : {fin}.")

def lire_phrase_des_charges(notes):
    """Documentation retirée de la version publique."""
    trouve = _PHRASE.search(str(notes or ''))
    if not trouve:
        raise ValueError('note des charges illisible')
    avant, apres = int(trouve[1]) * 100 + int(trouve[2]), int(trouve[3]) * 100 + int(trouve[4])
    if trouve[5] == _NON_RENSEIGNEE:
        return avant, apres, ''
    jour, mois, annee = (int(x) for x in trouve[5].split('/'))
    return avant, apres, date(annee, mois, jour).isoformat()

def _jour(valeur):
    try:
        return date.fromisoformat(str(valeur or '').strip()[:10])
    except ValueError:
        return None

def _est_montant(valeur):
    return isinstance(valeur, int) and valeur >= 0

def _mois_d_effet(debut):
    if debut.day == 1:
        return f"{debut.year:04d}-{debut.month:02d}"
    annee, mois = (debut.year + 1, 1) if debut.month == 12 else (debut.year, debut.month + 1)
    return f"{annee:04d}-{mois:02d}"

def _historique(conn, id_locataire):
    """Documentation retirée de la version publique."""
    return conn.execute(
        "SELECT h.date_revision, h.ancien_loyer, h.notes, h.indice, p.contenu, g.contenu FROM historique_revisions h "
        "LEFT JOIN preuves_revision_commerciale p ON p.id_revision = h.id_revision "
        "LEFT JOIN preuves_indexation_garage g ON g.id_revision = h.id_revision "
        "WHERE h.id_locataire = ? ORDER BY h.id_revision", (id_locataire,)).fetchall()

def _lignes_ecrites(historique, identite):
    """Documentation retirée de la version publique."""
    ecrites = {}
    for jour_brut, ancien, notes, indice, *_ in historique:
        if indice != INDICE_RENOUVELLEMENT:
            continue
        jour = _jour(jour_brut)
        if jour is None:
            raise RefusMetier(f"Historique des loyers de {identite} : la date d'un renouvellement est illisible. "
                              "Corrigez cette ligne.")
        ecrites[jour] = (ancien, notes)
    return ecrites

def _baux_a_ecrire(conn, id_locataire, ecrites):
    """Documentation retirée de la version publique."""
    derniere = max(ecrites, default=date.min)
    baux = {}
    for id_bail, debut, fin, loyer, charges in conn.execute(
            "SELECT id_bail, date_debut, date_fin, loyer_hc_bail, charges_bail FROM baux "
            "WHERE id_locataire = ? AND type_bail = 'Renouvellement' AND statut = 'Signé' "
            "AND COALESCE(date_generation, '') != '' ORDER BY version, id_bail", (id_locataire,)):
        jour = _jour(debut)
        if jour and jour > derniere:
            baux[jour] = (id_bail, fin, loyer, charges)
    return sorted(baux.items())

def _valeurs_du_bail(identite, jour, bail):
    """Documentation retirée de la version publique."""
    id_bail, fin, loyer, charges = bail
    quoi = f"Bail de renouvellement n° {id_bail} de {identite} (début au {jour.strftime('%d/%m/%Y')})"
    if not _est_montant(loyer) or loyer == 0:
        raise RefusMetier(f"{quoi} : le loyer est illisible ou nul. Corrigez le loyer de ce bail.")
    if not _est_montant(charges):
        raise RefusMetier(f"{quoi} : les charges sont illisibles. Corrigez les charges de ce bail.")
    fin = str(fin or '').strip()
    if fin and _jour(fin) is None:
        raise RefusMetier(f"{quoi} : la date de fin est illisible. Corrigez la date de fin de ce bail.")
    return loyer, charges, _jour(fin).isoformat() if fin else ''

def _controler_fiche(fiche, identite):
    for colonne in _MONTANTS_FICHE:
        if fiche.get(colonne) not in (None, '') and not _est_montant(fiche.get(colonne)):
            raise RefusMetier(f"Fiche de {identite} : un montant de loyer ou de charges est illisible. "
                              "Corrigez la fiche du locataire.")

def _valeurs_d_avant(identite, jour, ligne, mois):
    """Documentation retirée de la version publique."""
    ancien, notes = ligne
    try:
        charges, _, fin = lire_phrase_des_charges(notes)
        if not _est_montant(ancien):
            raise ValueError('ancien loyer illisible')
    except ValueError:
        raise RefusMetier(f"Historique des loyers de {identite}, renouvellement du {jour.strftime('%d/%m/%Y')} : "
                          "l'ancien loyer ou la note des charges est illisible. Corrigez cette ligne avant de "
                          f"préparer le mois {mois}.") from None
    return ancien, charges, fin

def _revision_posterieure(historique, mois):
    """Documentation retirée de la version publique."""
    for jour_brut, ancien, notes, indice, *preuves in sorted(historique, key=lambda ligne: str(ligne[0] or '')):
        if indice == INDICE_RENOUVELLEMENT or str(notes or '').startswith('Rattrapage'):
            continue
        jour = _jour(jour_brut)
        if jour is None or not _est_montant(ancien) or ancien == 0 or _mois_d_effet(jour) <= mois:
            continue
        if not any(_est_remplacee(contenu) for contenu in preuves):
            return jour, ancien
    return None

def _est_remplacee(contenu):
    try:
        return bool(json.loads(contenu or '{}').get('remplacee_le'))
    except ValueError:
        return False

def _poser_montants_d_avant(conn, copie, revision, mois):
    """Documentation retirée de la version publique."""
    from db.indexation_garage import ancien_forfait_pour_mois
    copie['loyer_hc_indexe'] = revision[1]
    forfait = ancien_forfait_pour_mois(conn, copie.get('id_locataire'), mois)
    if forfait is not None:
        copie['charges_actuelles'] = forfait

def fiche_pour_mois(conn, loc, mois):
    """Documentation retirée de la version publique."""
    copie = dict(loc)
    id_locataire = copie.get('id_locataire')
    identite = copie.get('identite_complete') or id_locataire
    historique = _historique(conn, id_locataire)
    ecrites = _lignes_ecrites(historique, identite)
    a_ecrire = _baux_a_ecrire(conn, id_locataire, ecrites)
    revision = _revision_posterieure(historique, mois)
    if not ecrites and not a_ecrire:
        if revision:
            _poser_montants_d_avant(conn, copie, revision, mois)
        return copie
    _controler_fiche(copie, identite)

    futur = next((jour for jour in sorted(ecrites) if _mois_d_effet(jour) > mois), None)
    effectifs = [(jour, bail) for jour, bail in a_ecrire if _mois_d_effet(jour) <= mois]
    if futur or effectifs:
        loyer, charges, _ = (_valeurs_d_avant(identite, futur, ecrites[futur], mois) if futur
                             else _valeurs_du_bail(identite, *effectifs[-1]))
        copie.update(loyer_hc_bail=loyer, loyer_hc_indexe=loyer, charges_bail=charges, charges_actuelles=charges)

    if revision and (revision[0] < futur if futur else not effectifs):
        _poser_montants_d_avant(conn, copie, revision, mois)

    suivant = next((jour for jour in sorted(ecrites) if jour.isoformat()[:7] > mois), None)
    if suivant:
        copie['date_expiration_bail'] = _valeurs_d_avant(identite, suivant, ecrites[suivant], mois)[2]
        return copie
    for jour, bail in a_ecrire:
        if jour.isoformat()[:7] <= mois:
            copie['date_expiration_bail'] = _valeurs_du_bail(identite, jour, bail)[2] or copie.get('date_expiration_bail')
    return copie

def _preparer(conn, id_locataire, identite, fiche, aujourdhui):
    """Documentation retirée de la version publique."""
    from db.loyers import get_montants_appel_locataire
    ecrites = _lignes_ecrites(_historique(conn, id_locataire), identite)
    echus = [(jour, bail) for jour, bail in _baux_a_ecrire(conn, id_locataire, ecrites) if jour <= aujourdhui]
    if not echus:
        return []
    _controler_fiche(fiche, identite)
    ecritures = []
    for jour, bail in echus:
        loyer, charges, fin = _valeurs_du_bail(identite, jour, bail)
        ancien_loyer, anciennes_charges = get_montants_appel_locataire(fiche)
        fin_avant = str(fiche.get('date_expiration_bail') or '').strip()
        if fin_avant and _jour(fin_avant) is None:
            raise RefusMetier(f"Fiche de {identite} : la date de fin du bail est illisible. "
                              "Corrigez la fiche du locataire.")
        fiche = dict(fiche, loyer_hc_bail=loyer, loyer_hc_indexe=loyer, charges_bail=charges,
                     charges_actuelles=charges, date_expiration_bail=fin or fiche.get('date_expiration_bail'))
        ecritures.append((jour, ancien_loyer, anciennes_charges, _jour(fin_avant), fiche))
    return ecritures

def appliquer_renouvellements_echus(conn, aujourdhui=None, refus=None, seulement=None):
    """Documentation retirée de la version publique."""
    aujourdhui = aujourdhui or date.today()
    colonnes = _MONTANTS_FICHE + ('date_expiration_bail',)
    locataires = conn.execute(
        "SELECT id_locataire, identite_complete, " + ", ".join(colonnes) + " FROM locataires "
        "WHERE COALESCE(archive, 0) = 0 AND COALESCE(statut_locataire, '') != 'Sorti' AND id_locataire IN "
        "(SELECT id_locataire FROM baux WHERE type_bail = 'Renouvellement' AND statut = 'Signé' "
        "AND COALESCE(date_generation, '') != '') ORDER BY id_locataire").fetchall()
    faits = []
    for ligne in locataires:
        id_locataire, identite = ligne[0], ligne[1] or ligne[0]
        if seulement not in (None, id_locataire):
            continue
        try:
            ecritures = _preparer(conn, id_locataire, identite, dict(zip(colonnes, tuple(ligne)[2:])), aujourdhui)
        except ValueError as illisible:
            logging.warning("Renouvellement non écrit pour le locataire %s : %s", id_locataire, illisible)
            continue
        for jour, ancien, anciennes_charges, fin_avant, fiche in ecritures:
            nouveau = fiche['loyer_hc_bail']
            try:
                conn.execute(
                    "UPDATE locataires SET loyer_hc_bail = ?, loyer_hc_indexe = ?, charges_bail = ?, "
                    "charges_actuelles = ?, date_expiration_bail = ?, date_dernier_renouvellement = ? "
                    "WHERE id_locataire = ?",
                    (nouveau, nouveau, fiche['charges_bail'], fiche['charges_bail'], fiche['date_expiration_bail'],
                     jour.isoformat(), id_locataire))
            except sqlite3.IntegrityError as erreur:
                logging.warning("Renouvellement non écrit pour le locataire %s : %s", id_locataire, erreur)
                if refus is not None:
                    refus.append(f"La fiche de {identite} n'a pas été mise à jour : un autre locataire occupe le même "
                                 "bien sur cette période. Corrigez le statut ou les dates de l'une des deux fiches.")
                break
            conn.execute(
                "INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, "
                "variation_pct, indice, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (id_locataire, jour.isoformat(), ancien, nouveau,
                 round((nouveau - ancien) * 100 / ancien, 2) if ancien else 0, INDICE_RENOUVELLEMENT,
                 phrase_des_charges(anciennes_charges, fiche['charges_bail'], fin_avant)))
            faits.append({'id_locataire': id_locataire, 'identite_complete': identite, 'date_effet': jour.isoformat(),
                          'ancien_loyer': ancien, 'nouveau_loyer': nouveau})
    return faits
