"""Documentation retirée de la version publique."""
from datetime import datetime

from db.biens_prets_gratuits import PretInvalide, enregistrer_pret, lister_prets_du_bien

MIGRATION_ID = '20261224_biens_prets_occupants'
LIENS = {'famille': 'membre de la famille', 'autre': 'autre personne', '': 'lien à préciser'}
LIENS_AU_CHOIX = ('famille', 'autre')
NOM_MAXIMUM = 120

PAGE_PERIMEE = "Cette page est périmée : les personnes de ce prêt ont changé depuis son affichage. Rechargez la fiche du bien."

DERNIERE_PERSONNE = ("Il faut au moins une personne. Si l'occupation est finie, saisissez son dernier jour dans « Fin du prêt ». "
                     "Ne retirez le prêt que s'il a été saisi par erreur.")

def migrer_prets_occupants(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS biens_prets_occupants (
            id_occupant  INTEGER PRIMARY KEY AUTOINCREMENT,
            id_pret      INTEGER NOT NULL REFERENCES biens_prets_gratuits(id_pret),
            nom          TEXT NOT NULL CHECK (TRIM(nom) <> ''),
            lien         TEXT NOT NULL DEFAULT '' CHECK (lien IN ('famille', 'autre', '')),
            id_associe   TEXT NULL,
            date_saisie  TEXT DEFAULT '',
            archive      INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
            date_archive TEXT DEFAULT ''
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_biens_prets_occupants_pret ON biens_prets_occupants(id_pret, archive)")

def _personne(id_occupant, nom, lien, id_associe):
    return {'id_occupant': id_occupant, 'nom': nom, 'lien': lien, 'libelle': LIENS[lien], 'id_associe': id_associe}

def personnes_des_prets(conn, periodes):
    """Documentation retirée de la version publique."""
    ids = ',' + ''.join(f"{p['id_pret']}," for p in periodes)
    lues = {}
    for ligne in conn.execute(
            "SELECT id_occupant, id_pret, nom, lien, id_associe FROM biens_prets_occupants "
            "WHERE archive = 0 AND instr(?, ',' || id_pret || ',') > 0 ORDER BY id_occupant", (ids,)).fetchall():
        lues.setdefault(ligne[1], []).append(_personne(ligne[0], ligne[2], ligne[3], ligne[4]))
    for p in periodes:
        if p['id_pret'] not in lues:
            nom = (p['occupant'] or '').strip()
            lues[p['id_pret']] = ([_personne(None, nom or p.get('nom_associe') or '', '', p['id_associe'])]
                                  if nom or p['id_associe'] else [])
    return lues

def personnes_du_pret(conn, periode):
    return personnes_des_prets(conn, [periode])[periode['id_pret']]

def etat_des_personnes(personnes):
    """Documentation retirée de la version publique."""
    return ';'.join(f"{p['id_occupant'] or 0}:{p['lien']}" for p in personnes)

def texte_des_personnes(personnes):
    """Documentation retirée de la version publique."""
    return ', '.join(f"{p['nom']} ({p['libelle']})" for p in personnes) or 'aucune'

def _verifier(conn, id_societe, saisies, deja=()):
    """Documentation retirée de la version publique."""
    noms = {p['nom'].casefold() for p in deja}
    associes = {p['id_associe'] for p in deja if p['id_associe']}
    verifiees = []
    for saisie in saisies:
        nom = str(saisie.get('nom') or '').strip()
        id_associe = str(saisie.get('id_associe') or '').strip() or None
        lien = saisie.get('lien')
        if id_associe:
            associe = conn.execute("SELECT nom_complet FROM associes WHERE id_associe = ? AND id_societe = ?",
                                   (id_associe, id_societe)).fetchone()
            if not associe:
                raise PretInvalide("Cet associé n'appartient pas à la société de ce bien : choisissez un associé de la "
                                   "société, ou laissez le champ vide si l'occupant n'est pas associé.")
            nom = nom or str(associe[0] or '').strip()
            if id_associe in associes:
                raise PretInvalide("Le même associé est choisi deux fois : gardez une seule ligne pour lui.")
            associes.add(id_associe)
        if not nom:
            raise PretInvalide("Une personne n'a pas de nom : saisissez son nom, ou retirez sa ligne.")
        if len(nom) > NOM_MAXIMUM:
            raise PretInvalide(f"Un nom dépasse {NOM_MAXIMUM} caractères : raccourcissez-le.")
        if lien is not None and lien not in LIENS_AU_CHOIX:
            raise PretInvalide(f"Précisez si {nom} est un membre de la famille.")
        if nom.casefold() in noms:
            raise PretInvalide(f"{nom} figure deux fois dans ce prêt : gardez une seule ligne.")
        noms.add(nom.casefold())
        verifiees.append(_personne(None, nom, lien or '', id_associe))
    return verifiees

def _ecrire(conn, id_pret, personne):
    personne['id_occupant'] = conn.execute(
        "INSERT INTO biens_prets_occupants (id_pret, nom, lien, id_associe, date_saisie) VALUES (?, ?, ?, ?, ?)",
        (id_pret, personne['nom'], personne['lien'], personne['id_associe'],
         datetime.now().isoformat(timespec='seconds'))).lastrowid

def _reporter_la_premiere(conn, id_pret):
    """Documentation retirée de la version publique."""
    premiere = conn.execute("SELECT nom, id_associe FROM biens_prets_occupants WHERE id_pret = ? AND archive = 0 "
                            "ORDER BY id_occupant LIMIT 1", (id_pret,)).fetchone()
    conn.execute("UPDATE biens_prets_gratuits SET occupant = ?, id_associe = ? WHERE id_pret = ?",
                 (premiere[0], premiere[1], id_pret))

def enregistrer_pret_avec_personnes(conn, id_bien, date_debut, date_fin, personnes, notes='', id_bien_logement=None,
                                    dates_a_confirmer=0):
    """Documentation retirée de la version publique."""
    bien = conn.execute("SELECT id_societe FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    verifiees = _verifier(conn, bien[0], personnes) if bien else []
    premiere = verifiees[0] if verifiees else {'nom': '', 'id_associe': None}
    id_pret = enregistrer_pret(conn, id_bien, date_debut, date_fin, premiere['nom'], premiere['id_associe'], notes,
                               id_bien_logement, dates_a_confirmer)
    for personne in verifiees:
        _ecrire(conn, id_pret, personne)
    return id_pret

def _ouvrir(conn, id_bien, id_pret, attendu):
    """Documentation retirée de la version publique."""
    bien = conn.execute("SELECT id_societe FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    periode = next((p for p in lister_prets_du_bien(conn, id_bien) if p['id_pret'] == id_pret), None)
    if not bien or periode is None:
        raise PretInvalide("Cette période n'existe pas sur ce bien (ou elle est déjà retirée).")
    personnes = personnes_du_pret(conn, periode)
    if attendu != etat_des_personnes(personnes):
        raise PretInvalide(PAGE_PERIMEE)
    return bien[0], personnes

def _materialiser(conn, id_pret, personnes):
    """Documentation retirée de la version publique."""
    for personne in personnes:
        if personne['id_occupant'] is None:
            personne['nom'] = personne['nom'] or _nom_de_l_associe(conn, personne['id_associe'])
            _ecrire(conn, id_pret, personne)

def _nom_de_l_associe(conn, id_associe):
    ligne = conn.execute("SELECT nom_complet FROM associes WHERE id_associe = ?", (id_associe,)).fetchone()
    return str((ligne[0] if ligne else '') or '').strip() or 'Associé'

def _rang(personnes, id_occupant):
    for rang, personne in enumerate(personnes):
        if str(personne['id_occupant'] or '') == str(id_occupant or ''):
            return rang
    raise PretInvalide("Cette personne est déjà retirée de ce prêt.")

def ajouter_personne(conn, id_bien, id_pret, saisie, attendu):
    id_societe, personnes = _ouvrir(conn, id_bien, id_pret, attendu)
    (neuve,) = _verifier(conn, id_societe, [saisie], deja=personnes)
    _materialiser(conn, id_pret, personnes)
    _ecrire(conn, id_pret, neuve)
    _reporter_la_premiere(conn, id_pret)

def retirer_personne(conn, id_bien, id_pret, id_occupant, attendu):
    _societe, personnes = _ouvrir(conn, id_bien, id_pret, attendu)
    rang = _rang(personnes, id_occupant)
    if len(personnes) == 1:
        raise PretInvalide(DERNIERE_PERSONNE)
    _materialiser(conn, id_pret, personnes)
    conn.execute("UPDATE biens_prets_occupants SET archive = 1, date_archive = ? WHERE id_occupant = ?",
                 (datetime.now().isoformat(timespec='seconds'), personnes[rang]['id_occupant']))
    _reporter_la_premiere(conn, id_pret)

def preciser_lien(conn, id_bien, id_pret, id_occupant, lien, attendu):
    _societe, personnes = _ouvrir(conn, id_bien, id_pret, attendu)
    rang = _rang(personnes, id_occupant)
    if lien not in LIENS_AU_CHOIX:
        raise PretInvalide(f"Précisez si {personnes[rang]['nom']} est un membre de la famille.")
    _materialiser(conn, id_pret, personnes)
    conn.execute("UPDATE biens_prets_occupants SET lien = ? WHERE id_occupant = ?", (lien, personnes[rang]['id_occupant']))
    _reporter_la_premiere(conn, id_pret)
