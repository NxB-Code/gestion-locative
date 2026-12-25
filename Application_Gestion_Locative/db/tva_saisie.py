"""Documentation retirée de la version publique."""
import logging

from db.fiscal import tva_echeance as te
from services.refus_metier import RefusMetier

MSG_TVA_CHARGES_BAIL_CHANGE = ("Charges non modifiées : le réglage du bail sur la TVA des charges a changé depuis la création de cette "
                               "échéance. Remettez les charges d'origine, ou recalculez la TVA de l'échéance (« Recalculer la TVA "
                               "de cette échéance », sur l'avis du mois).")

_NON_CALCULE = (None, 0, None)

class RefusTvaCharges(RefusMetier):
    """Documentation retirée de la version publique."""

JOURNAL_CHANGEMENT_DE_BIEN = "TVA refaite : l'échéance est déplacée vers un locataire d'un autre bien"
JOURNAL_NON_CALCULEE = ("TVA de l'échéance remise à « non calculée » : la TVA enregistrée était illisible ou incalculable "
                        "(ancienne valeur brute ci-contre)")

class _Triplet(tuple):
    """Documentation retirée de la version publique."""

    def __new__(cls, valeurs, avant=None, motif=JOURNAL_CHANGEMENT_DE_BIEN, porte_reste=False):
        self = super().__new__(cls, valeurs)
        self.avant = avant
        self.motif = motif
        self.porte_reste = porte_reste
        return self

def _id_bien(conn, id_locataire):
    ligne = conn.execute("SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    return (ligne[0] or None) if ligne else None

def _contexte(conn, id_bien):
    """Documentation retirée de la version publique."""
    return te.contexte_tva_du_bien(conn, id_bien) if id_bien else te.CONTEXTE_SANS_BIEN

def triplet_saisi(conn, id_locataire, loyer, charges):
    """Documentation retirée de la version publique."""
    contexte = _contexte(conn, _id_bien(conn, id_locataire))
    try:
        return _Triplet(te.figement_tva(loyer, charges, contexte, **te.parametres_bail_tva(conn, id_locataire, charges)))
    except ValueError as exc:
        logging.warning("[flux_ajouter] TVA non calculée (réglage du bail illisible) : %s (%s)", id_locataire, exc)
        return _Triplet(_NON_CALCULE)

def _ligne_avant(conn, id_transaction):
    """Documentation retirée de la version publique."""
    curseur = conn.execute("SELECT id_locataire, mois_facturation, loyer_hc_appele, charges_appelees, remise_base, remise_taxe, "
                           f"{te.sql_tva_figee(None)} FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))
    ligne = curseur.fetchone()
    return None if ligne is None else dict(zip([c[0] for c in curseur.description], ligne))

def triplet_modifie(conn, id_transaction, id_locataire_apres, loyer, charges):
    """Documentation retirée de la version publique."""
    avant = _ligne_avant(conn, id_transaction)
    if avant is None:
        return _Triplet(_NON_CALCULE)
    bien_avant = _id_bien(conn, avant['id_locataire'])
    bien_apres = bien_avant if id_locataire_apres == avant['id_locataire'] else _id_bien(conn, id_locataire_apres)
    forcer = bien_apres != bien_avant
    try:
        triplet = te.tva_a_figer(avant, loyer, _contexte(conn, bien_apres), forcer, charges=charges,
                                 bail=te.parametres_bail_tva(conn, id_locataire_apres, charges),
                                 bail_avant=te.parametres_bail_tva(conn, id_locataire_apres, avant['charges_appelees']))
    except te.RefusPartCharges:
        raise RefusTvaCharges(MSG_TVA_CHARGES_BAIL_CHANGE) from None
    except (ValueError, te.TvaIllisible) as exc:
        logging.warning("[flux_modifier] TVA non calculée : %s (%s)", id_transaction, exc)
        return _Triplet(_NON_CALCULE, avant=_brut(avant), motif=JOURNAL_NON_CALCULEE)
    return _Triplet(triplet, avant=_brut(avant) if forcer else None)

def _brut(ligne):
    """Documentation retirée de la version publique."""
    return (ligne['taux_tva_pdm'], ligne['tva_appelee'], ligne['tva_base_ht'])

def avec_triplet(ligne, triplet):
    """Documentation retirée de la version publique."""
    taux, tva, base = triplet
    return {**ligne, 'taux_tva_pdm': taux, 'tva_appelee': tva, 'tva_base_ht': base}

def _lisible(triplet):
    taux, tva, base = triplet
    centimes = lambda v: 'aucune' if v is None else f"{v / 100:.2f}".replace('.', ',') + ' EUR'
    return f"taux {'non calculé' if taux is None else te.libelle_taux(taux)} ; TVA en sus {centimes(tva)} ; base {centimes(base)}"

_DEBUT_DU_TRIMESTRE = ('01', '01', '01', '04', '04', '04', '07', '07', '07', '10', '10', '10')

_SQL_LOCATAIRE_DU_BAIL = ("SELECT l.*, b.regime_location AS bail_regime, b.type_lot AS bail_type_lot, b.zone_tendue AS bail_zone_tendue, "
                          "b.id_societe AS bail_id_societe, s.forme_juridique AS bail_forme_juridique "
                          "FROM locataires l LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien "
                          "LEFT JOIN societes s ON b.id_societe = s.id_societe ")

def _lignes(conn, requete, params):
    """Documentation retirée de la version publique."""
    curseur = conn.execute(requete, params)
    noms = [c[0] for c in curseur.description]
    return [dict(zip(noms, ligne)) for ligne in curseur.fetchall()]

def _hors_taxe_positif(triplet):
    """Documentation retirée de la version publique."""
    taux, tva, base = triplet
    return bool(taux and taux > 0 and tva and tva > 0 and base)

def _reste_du_mois(conn, id_locataire, mois, triplet, locataire=None):
    """Documentation retirée de la version publique."""
    if not _hors_taxe_positif(triplet):
        return None
    if locataire is None:
        lus = _lignes(conn, _SQL_LOCATAIRE_DU_BAIL + "WHERE l.id_locataire = ?", (id_locataire,))
        if not lus:
            return None
        locataire = lus[0]
    if (locataire.get('periodicite_avis') or 'mensuel') != 'trimestriel':
        return None
    from db.avis_periodicite import trimestre_du_mois
    if trimestre_du_mois(mois) is None:
        return None
    if mois[5:7] not in ('03', '06', '09', '12'):
        from db.gestion import analyser_fin_bail
        if (analyser_fin_bail(locataire, avec_points=False)['fin'] or '')[:7] != mois:
            return None
    from db.ventilation_loyers import sql_flux_vivant
    autres_mois = _lignes(
        conn, f"SELECT loyer_hc_appele, charges_appelees, remise_base, remise_taxe, {te.sql_tva_figee('f')} FROM flux_financiers f "
              f"WHERE f.id_locataire = ? AND f.mois_facturation >= ? AND f.mois_facturation < ? AND {sql_flux_vivant('f')}",
        (id_locataire, mois[:5] + _DEBUT_DU_TRIMESTRE[int(mois[5:7]) - 1], mois))
    if not autres_mois:
        return None
    taux, _tva, base = triplet
    autres = []
    for ligne in autres_mois:
        try:
            figee = te.tva_du_flux(ligne)
        except te.TvaIllisible:
            return None
        if figee.nature != te.NATURE_HT or figee.taux_pdm != taux or not figee.tva_en_sus or figee.tva_en_sus <= 0:
            return None
        autres.append((figee.base_ht, figee.tva_en_sus))
    return te.tva_du_dernier_mois(autres, base, taux)

def tva_avec_reste(conn, id_locataire, mois, triplet, *, locataire=None):
    """Documentation retirée de la version publique."""
    reste = _reste_du_mois(conn, id_locataire, mois, triplet, locataire)
    if reste is None:
        return triplet
    valeurs = (triplet[0], reste, triplet[2])
    return _Triplet(valeurs, avant=getattr(triplet, 'avant', None), motif=getattr(triplet, 'motif', JOURNAL_CHANGEMENT_DE_BIEN),
                    porte_reste=True)

def journaliser_figement(conn, id_transaction, id_locataire, mois, porte_reste):
    """Documentation retirée de la version publique."""
    if porte_reste or conn.execute("SELECT 1 FROM tva_reste_journal WHERE id_transaction = ? LIMIT 1", (id_transaction,)).fetchone():
        conn.execute("INSERT INTO tva_reste_journal (id_transaction, id_locataire, mois_facturation, porte_reste) VALUES (?, ?, ?, ?)",
                     (id_transaction, id_locataire, mois, 1 if porte_reste else 0))

def tva_reste_du_flux(conn, id_transaction):
    """Documentation retirée de la version publique."""
    lus = _lignes(
        conn, "SELECT l.*, b.regime_location AS bail_regime, b.type_lot AS bail_type_lot, b.zone_tendue AS bail_zone_tendue, "
              "b.id_societe AS bail_id_societe, s.forme_juridique AS bail_forme_juridique, f.id_locataire AS id_locataire, "
              "f.mois_facturation AS mois_facturation, f.loyer_hc_appele AS loyer_hc_appele, f.charges_appelees AS charges_appelees, "
              f"f.remise_base AS remise_base, f.remise_taxe AS remise_taxe, {te.sql_tva_figee('f')} "
              "FROM flux_financiers f LEFT JOIN locataires l ON l.id_locataire = f.id_locataire "
              "LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien LEFT JOIN societes s ON b.id_societe = s.id_societe "
              "WHERE f.id_transaction = ?", (id_transaction,))
    if not lus:
        return None
    ligne = lus[0]
    try:
        figee = te.tva_du_flux(ligne)
    except te.TvaIllisible:
        return None
    return _reste_du_mois(conn, ligne['id_locataire'], ligne['mois_facturation'], (figee.taux_pdm, figee.tva_en_sus, figee.base_ht),
                          locataire=ligne)

def rythme_avis_verrouille(conn, id_locataire):
    """Documentation retirée de la version publique."""
    if conn.execute("SELECT 1 FROM factures_loyer WHERE id_locataire = ? LIMIT 1", (id_locataire,)).fetchone():
        return True
    from db.ventilation_loyers import sql_flux_vivant
    return conn.execute(
        "SELECT 1 FROM tva_reste_journal j JOIN flux_financiers f ON f.id_transaction = j.id_transaction "
        f"WHERE f.id_locataire = ? AND {sql_flux_vivant('f')} "
        "AND j.id = (SELECT MAX(j2.id) FROM tva_reste_journal j2 WHERE j2.id_transaction = j.id_transaction) "
        "AND j.id_locataire = f.id_locataire AND j.porte_reste = 1 LIMIT 1", (id_locataire,)).fetchone() is not None

def refus_restauration_par_le_rythme(conn, id_transaction, mois, nom):
    """Documentation retirée de la version publique."""
    derniere = conn.execute("SELECT id_locataire, porte_reste FROM tva_reste_journal WHERE id_transaction = ? ORDER BY id DESC LIMIT 1",
                            (id_transaction,)).fetchone()
    if derniere is None or derniere[1] != 1:
        return None
    flux = conn.execute("SELECT f.id_locataire, l.periodicite_avis, l.statut_locataire, l.id_bien_affecte FROM flux_financiers f "
                        "LEFT JOIN locataires l ON l.id_locataire = f.id_locataire WHERE f.id_transaction = ?", (id_transaction,)).fetchone()
    if flux is None or derniere[0] != flux[0] or (flux[1] or 'mensuel') == 'trimestriel':
        return None
    from db.avis_periodicite import (RAISON_BIEN_NON_TAXE, RAISON_LOCATAIRE_SORTI, RAISON_RYTHME_VERROUILLE,
                                     TEXTE_RESTAURATION_HORS_LOGICIEL, TEXTE_RESTAURATION_RYTHME, bail_soumis_tva)
    if flux[2] == 'Sorti':
        raison = RAISON_LOCATAIRE_SORTI
    elif rythme_avis_verrouille(conn, flux[0]):
        raison = RAISON_RYTHME_VERROUILLE
    elif not bail_soumis_tva(conn, flux[3]):
        raison = RAISON_BIEN_NON_TAXE
    else:
        return TEXTE_RESTAURATION_RYTHME.format(mois=mois, nom=nom)
    return TEXTE_RESTAURATION_HORS_LOGICIEL.format(mois=mois, nom=nom, raison=raison)

def ecrire_tva_figee(conn, id_transaction, triplet):
    """Documentation retirée de la version publique."""
    flux = _lignes(conn, "SELECT mois_facturation, id_locataire FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))
    if flux and _hors_taxe_positif(triplet):
        triplet = tva_avec_reste(conn, flux[0]['id_locataire'], flux[0]['mois_facturation'], triplet)
    conn.execute("UPDATE flux_financiers SET taux_tva_pdm = ?, tva_appelee = ?, tva_base_ht = ? WHERE id_transaction = ?",
                 (*triplet, id_transaction))
    if flux:
        journaliser_figement(conn, id_transaction, flux[0]['id_locataire'], flux[0]['mois_facturation'],
                             getattr(triplet, 'porte_reste', False))
    avant = getattr(triplet, 'avant', None)
    if avant is not None:
        motif = getattr(triplet, 'motif', JOURNAL_CHANGEMENT_DE_BIEN)
        conn.execute("INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres) "
                     "VALUES ('modification', 'flux', ?, ?, ?, ?)",
                     (id_transaction, motif,

                      f"brut {avant!r}" if motif == JOURNAL_NON_CALCULEE else _lisible(avant), _lisible(triplet)))

def preneurs_soumis_a_la_tva(conn, locataires):
    """Documentation retirée de la version publique."""
    from db.quittances_tva import _bail_habitation_sans_tva
    soumis, a_renseigner = [], []
    for loc in locataires or []:
        id_bien = _id_bien(conn, loc['id_locataire'])
        if not id_bien or _bail_habitation_sans_tva(conn, id_bien, []):
            continue
        statut = _contexte(conn, id_bien).statut
        if statut in (te.TAXE, te.A_RENSEIGNER):
            soumis.append(loc['id_locataire'])
        if statut == te.A_RENSEIGNER:
            a_renseigner.append(loc['id_locataire'])
    return soumis, a_renseigner

def loyers_sans_tva_calculee(conn, par_flux):
    """Documentation retirée de la version publique."""
    preneurs = [{'id_locataire': i} for i in sorted({e['id_locataire'] for e in par_flux if e['id_locataire']})]
    soumis = preneurs_soumis_a_la_tva(conn, preneurs)[0]
    lues = [(e, _ligne_avant(conn, e['id_transaction'])) for e in par_flux if e['id_locataire'] in soumis]
    vises = [(str(ligne['mois_facturation'] or ''), e['id_transaction'], e['paye']) for e, ligne in lues
             if te.tva_du_flux(ligne).statut == te.NON_CALCULEE]
    return _temoin(vises)

def loyers_tva_comprise(conn, par_flux):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import saisi_tva_comprise
    lues = [(e, _ligne_avant(conn, e['id_transaction'])) for e in par_flux]
    return _temoin([(str(ligne['mois_facturation'] or ''), e['id_transaction'], e['paye']) for e, ligne in lues if saisi_tva_comprise(ligne)])

def _temoin(vises):
    """Documentation retirée de la version publique."""
    return {'nb': len(vises), 'montant': sum(paye for _mois, _id, paye in vises),
            'premier': min(vises, key=lambda v: (v[0], v[1]))[1] if vises else None}

def champ_appele(contexte, valeurs, retour_carte):
    """Documentation retirée de la version publique."""
    if contexte.get('action') != 'Ajouter':
        flux_taxe = contexte['flux_taxe'] if 'flux_taxe' in contexte else te.taux_fige_positif(contexte.get('transaction'))
        return {'flux_taxe': flux_taxe, 'preneurs_soumis': [], 'preneurs_a_renseigner': []}
    from db.core import get_db_context
    with get_db_context() as conn:
        soumis, a_renseigner = preneurs_soumis_a_la_tva(conn, contexte.get('locataires'))
    choisi = (retour_carte.get('parent') if retour_carte else valeurs.get('id_locataire')) or ''
    return {'preneurs_soumis': soumis, 'preneurs_a_renseigner': a_renseigner, 'preneur_choisi': choisi, 'flux_taxe': choisi in soumis}
