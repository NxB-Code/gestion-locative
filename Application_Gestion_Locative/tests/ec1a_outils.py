"""Documentation retirée de la version publique."""
import sqlite3

from db import methode_taxe_fonciere as mtf

SOC = 'SOC-EC'

def sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        resultat = conn.execute(requete, params).fetchall()
        conn.commit()
        return resultat
    finally:
        conn.close()

def lecture(db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def methodes_suivies(db, id_societe, methode=mtf.METHODE_SIX_SIX):
    """Documentation retirée de la version publique."""
    conn = lecture(db)
    try:
        conn.execute(
            "INSERT INTO methode_taxe_fonciere (id_societe, id_exercice, methode) "
            "SELECT e.id_societe, e.id_exercice, ? FROM exercices_comptables e "
            "WHERE e.id_societe = ? AND COALESCE(e.archive, 0) = 0 AND NOT EXISTS (SELECT 1 FROM methode_taxe_fonciere m "
            "WHERE m.id_societe = e.id_societe AND m.id_exercice = e.id_exercice) ORDER BY e.date_debut",
            (methode, id_societe))
        conn.commit()
    finally:
        conn.close()

def regler_calendrier(db, id_societe, cle):
    """Documentation retirée de la version publique."""
    from db.rattachement_referentiel import ecrire_reglage
    conn = sqlite3.connect(db)
    try:
        ecrire_reglage(conn, id_societe, cle)
        conn.commit()
    finally:
        conn.close()

def societe(db, ident=SOC, regime_2026='2072-IR', regime='', forme='SCI', cloture=''):
    sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, regime_fiscal_2026, forme_juridique, "
            "date_cloture_exercice, archive) VALUES (?, ?, ?, ?, ?, ?, 0)",
        (ident, 'SCI ' + ident, regime, regime_2026, forme, cloture))

def bien(db, ident, id_societe=SOC, regime_location='Vide'):
    sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, "
            "statut_bien, regime_location, archive) VALUES (?, ?, ?, 60000, 5000, 45.0, 'Loué', ?, 0)",
        (ident, id_societe, 'Adresse ' + ident, regime_location))

def locataire(db, ident, id_bien, reprise=None):
    sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
            "date_expiration_bail, statut_locataire, loyer_hc_bail, archive) "
            "VALUES (?, ?, ?, '2024-01-01', '', 'Actif', 60000, 0)", (ident, 'Locataire ' + ident, id_bien))
    if reprise:
        sql(db, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (reprise, ident))

def poser_reprise(db, id_locataire, reprise):
    sql(db, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (reprise, id_locataire))

def flux(db, ident, id_locataire, mois, loyer=60000, charges=5000, encaisse=0, date_encaissement='',
         statut='Soldé', archive=0, report=0):
    """Documentation retirée de la version publique."""
    sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
            "charges_appelees, report_mois_precedent, total_appele, total_encaisse_reel, date_encaissement, "
            "statut_paiement, archive) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (ident, mois, id_locataire, loyer, charges, report, loyer + charges + report, encaisse, date_encaissement,
         statut, archive))

def detail(db, id_transaction, date_paiement, montant):
    sql(db, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement) "
            "VALUES (?, ?, ?, 'Virement')", (id_transaction, date_paiement, montant))

def versement(db, ident, id_bien, debut, fin, brut, honoraires=0, date='2026-03-01', id_locataire=None):
    sql(db, "INSERT INTO versements_gestionnaire (id_versement, id_bien, id_locataire, date_versement, "
            "periode_debut, periode_fin, loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues, "
            "montant_net_recu, gestionnaire_nom, date_import) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 'Agence Test', "
            "'2026-01-01T10:00:00')", (ident, id_bien, id_locataire, date, debut, fin, brut, honoraires,
                                       brut - honoraires))

def exercice(db, debut, fin, statut='clos', id_societe=SOC, archive=0):
    sql(db, "INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, statut, archive) "
            "VALUES (?, ?, ?, ?, ?, ?)", (f'EX-{id_societe}-{debut}', id_societe, debut, fin, statut, archive))

def depot(db, nature, debut, fin, date_depot, estimee=0, rectificative=0, id_societe=SOC, archive=0, note=''):
    """Documentation retirée de la version publique."""
    sql(db, "INSERT INTO declarations_deposees (id_societe, nature, periode_debut, periode_fin, date_depot, "
            "date_estimee, rectificative, archive, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (id_societe, nature, debut, fin, date_depot, estimee, rectificative, archive, note))

def paye(db, ident, id_locataire, mois, date_paiement, loyer=60000, charges=5000, **kw):
    """Documentation retirée de la version publique."""
    flux(db, ident, id_locataire, mois, loyer=loyer, charges=charges, encaisse=loyer + charges, **kw)
    detail(db, ident, date_paiement, loyer + charges)

def semis_simple(db, regime_2026='2072-IR', forme='SCI', cloture='', id_societe=SOC, id_bien='BIEN-EC',
                 id_locataire='LOC-EC', regime=''):
    """Documentation retirée de la version publique."""
    societe(db, id_societe, regime_2026=regime_2026, regime=regime, forme=forme, cloture=cloture)
    bien(db, id_bien, id_societe)
    locataire(db, id_locataire, id_bien)
    return id_societe, id_bien, id_locataire

def flux_sans_controle(db, ident, id_locataire, mois, loyer, charges, total, encaisse=0):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    try:
        conn.execute("PRAGMA ignore_check_constraints = ON")
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                     "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, archive) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, 'Soldé', 0)",
                     (ident, mois, id_locataire, loyer, charges, total, encaisse))
        conn.commit()
    finally:
        conn.close()

def formulaires_rendus(page_html):
    """Documentation retirée de la version publique."""
    from html.parser import HTMLParser

    class _Lecteur(HTMLParser):
        def __init__(self):
            super().__init__()
            self.formulaires, self._courant, self._select = [], None, None

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == 'form' and (a.get('method') or '').lower() == 'post':
                self._courant = (a.get('action'), [])
                self.formulaires.append(self._courant)
            elif self._courant is None:
                return
            elif tag == 'input':
                genre = (a.get('type') or 'text').lower()
                if genre == 'checkbox' and 'checked' not in a:
                    return
                if a.get('name'):
                    self._courant[1].append((a['name'], a.get('value', 'on' if genre == 'checkbox' else '')))
            elif tag == 'select':
                self._select = [a.get('name'), None]
            elif tag == 'option' and self._select is not None and 'selected' in a:
                self._select[1] = a.get('value', '')

        def handle_endtag(self, tag):
            if tag == 'form':
                self._courant = None
            elif tag == 'select' and self._select is not None and self._courant is not None:
                self._courant[1].append((self._select[0], self._select[1] or ''))
                self._select = None

    lecteur = _Lecteur()
    lecteur.feed(page_html)
    return lecteur.formulaires

def cocher(champs, nom):
    """Documentation retirée de la version publique."""
    i = max(k for k, (n, _) in enumerate(champs) if n == nom)
    return champs[:i + 1] + [(nom, '1')] + champs[i + 1:]

def decocher(champs, nom):
    """Documentation retirée de la version publique."""
    return [(n, v) for n, v in champs if not (n == nom and v == '1')]
