"""Documentation retirée de la version publique."""
import argparse
import calendar
import contextlib
import os
import random
import shutil
import sqlite3
import sys
import unicodedata
import uuid
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
APP_DIR = RACINE / "Application_Gestion_Locative"
GRAINE = 20261011

class RefusCheminReel(ValueError):
    """Documentation retirée de la version publique."""

def _norm(texte):
    texte = unicodedata.normalize("NFC", str(texte))
    return os.path.normcase(texte)

def _nom_dossier_donnees(nom):
    nfd = unicodedata.normalize("NFD", nom).lower()
    nfd = "".join(c for c in nfd if unicodedata.category(c) != "Mn")
    return nfd == "donnees"

def _est_chemin_base_reelle(chemin):
    """Documentation retirée de la version publique."""
    chemin = Path(chemin)
    if chemin.name.lower() != "gestion.db":
        return False
    if not _nom_dossier_donnees(chemin.parent.name):
        return False
    return chemin.parent.parent.name.lower() == "application_gestion_locative"

def _dans_un_depot_git(chemin):
    for parent in Path(chemin).parents:
        if (parent / ".git").exists():
            return True
    return False

def verifier_chemin_cible(chemin, remplacer=False):
    """Documentation retirée de la version publique."""
    brut = Path(os.path.expandvars(str(chemin)))
    cible = brut.resolve()
    reels = {
        _norm(APP_DIR / "données" / "gestion.db"),
        _norm(APP_DIR / "donnees" / "gestion.db"),
    }
    if _norm(cible) in reels or _norm(brut.absolute()) in reels:
        raise RefusCheminReel(
            "Refus : ce chemin est la base reelle du logiciel. "
            "Choisissez un chemin hors du dossier du logiciel."
        )
    parties = [p.lower() for p in cible.parts]
    if _est_chemin_base_reelle(cible) and any(p == "gestion locative (principal)" for p in parties):
        raise RefusCheminReel(
            "Refus : ce chemin est celui d'une base du dossier 'Gestion locative (principal)'."
        )
    if any(p.startswith("sauvegardes") for p in parties):
        raise RefusCheminReel("Refus : ne jamais ecrire dans un dossier de sauvegardes.")
    if _dans_un_depot_git(cible):
        raise RefusCheminReel(
            "Refus : le chemin est dans un depot git. Generez le jeu hors du depot."
        )
    if cible.exists():
        if not remplacer:
            raise RefusCheminReel(
                f"Refus : {cible} existe deja. Relancez avec --remplacer pour l'ecraser."
            )
        if cible.is_dir():
            raise RefusCheminReel("Refus : le chemin cible est un dossier.")
    return cible

def E(euros):
    """Documentation retirée de la version publique."""
    return int(round(float(euros) * 100))

def ajouter_annees(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)

def ajouter_mois(d, n):
    total = d.year * 12 + (d.month - 1) + n
    annee, mois = divmod(total, 12)
    mois += 1
    return date(annee, mois, min(d.day, calendar.monthrange(annee, mois)[1]))

def premier_du_mois(d):
    return date(d.year, d.month, 1)

def mois_str(d):
    return d.strftime("%Y-%m")

def trimestre_precedent(d):
    """Documentation retirée de la version publique."""
    q = (d.month - 1) // 3 + 1
    q -= 1
    annee = d.year
    if q == 0:
        q, annee = 4, annee - 1
    return q, annee

def liste_mois(debut, fin):
    cur, res = premier_du_mois(debut), premier_du_mois(fin)
    out = []
    while cur <= res:
        out.append(cur)
        cur = ajouter_mois(cur, 1)
    return out

SOCIETES = [
    dict(id="SCI-ORMES", nom="SCI Les Trois Ormes", forme="SCI", regime="IR", regime26="2072-IR",
         siren="999000011", adresse="8 place des Tanneurs Imaginaires, 99003 Fictiville",
         parts=1000, tva=0, rep="Élise Fictive"),
    dict(id="SCI-RIVAGE", nom="SCI Rivage Nord", forme="SCI", regime="IR", regime26="2072-IR",
         siren="999000029", adresse="21 quai des Mariniers Fictifs, 79000 Niort",
         parts=600, tva=0, rep="Bastien Rivard"),
    dict(id="SCI-ATLAS", nom="SCI Atlas Patrimoine", forme="SCI", regime="IS", regime26="2065-IS",
         siren="999000037", adresse="3 rue des Cartographes Rêveurs, 44000 Nantes",
         parts=2000, tva=1, rep="Élise Fictive", num_tva="FR47999000037"),
    dict(id="P-MARCHETTI", nom="Julien Marchetti (LMNP)", forme="Personne physique", regime="LMNP",
         regime26="LMNP-BIC", siren="", adresse="17 rue des Pivoines Fictives, 59000 Lille",
         parts=0, tva=0, rep="Julien Marchetti"),
    dict(id="P-VARENNES", nom="Hélène Varennes (revenus mixtes)", forme="Personne physique",
         regime="IR", regime26="mixte-BIC-2044", siren="",
         adresse="5 allée des Mésanges Inventées, 37000 Tours", parts=0, tva=0,
         rep="Hélène Varennes"),
]

ASSOCIES = [
    ("SCI-ORMES", "Élise Fictive", "Gérant", 600),
    ("SCI-ORMES", "Paul Fictif", "Associé", 300),
    ("SCI-ORMES", "Jeanne Fictive", "Associé", 100),
    ("SCI-RIVAGE", "Bastien Rivard", "Gérant", 360),
    ("SCI-RIVAGE", "Camille Rivard", "Associé", 240),
    ("SCI-ATLAS", "Élise Fictive", "Président", 1200),
    ("SCI-ATLAS", "Bastien Rivard", "Associé", 800),
]

BIENS = [
    dict(id="ORM-A1", soc="SCI-ORMES", rue="14 rue des Glycines d'Or Fictives", cp="99003", ville="Fictiville",
         type="Appartement", regime="Vide", m2=64, loyer=780, ch=90, annee=1972, dpe="C", pieces=3,
         statut="Loué", achat=232000, tf=1180, ass=190, tendue=1, acq="2018-06-15", copro=310),
    dict(id="ORM-A2", soc="SCI-ORMES", rue="14 rue des Glycines d'Or Fictives", cp="99003", ville="Fictiville",
         type="Appartement", regime="Vide", m2=44, loyer=620, ch=60, annee=1972, dpe="D", pieces=2,
         statut="Loué", achat=168000, tf=860, ass=150, tendue=1, acq="2019-02-01", copro=240),
    dict(id="ORM-A3", soc="SCI-ORMES", rue="9 impasse du Vieux Lavoir Fictif", cp="99007", ville="Fictiville",
         type="Studio", regime="Vide", m2=24, loyer=480, ch=45, annee=1955, dpe="G", pieces=1,
         statut="Loué", achat=96000, tf=540, ass=110, tendue=1, acq="2020-09-10", copro=160),
    dict(id="ORM-P1", soc="SCI-ORMES", rue="14 rue des Glycines d'Or Fictives", cp="99003", ville="Fictiville",
         type="Parking", regime="Vide", m2=12, loyer=90, ch=0, annee=1972, dpe="", pieces=0,
         statut="Loué", achat=18000, tf=95, ass=0, tendue=1, acq="2018-06-15", copro=35),
    dict(id="ORM-V1", soc="SCI-ORMES", rue="22 rue de la Boulangerie Rose Fictive", cp="99001", ville="Fictiville",
         type="Appartement", regime="Vide", m2=39, loyer=590, ch=55, annee=1988, dpe="B", pieces=2,
         statut="Vacant", achat=142000, tf=720, ass=130, tendue=1, acq="2021-03-20", copro=220),
    dict(id="RIV-A1", soc="SCI-RIVAGE", rue="3 chemin des Vignes Rieuses Fictives", cp="79000", ville="Niort",
         type="Maison", regime="Vide", m2=98, loyer=890, ch=60, annee=1996, dpe="E", pieces=5,
         statut="Loué", achat=205000, tf=1640, ass=240, tendue=0, acq="2017-11-05", copro=0),
    dict(id="RIV-A2", soc="SCI-RIVAGE", rue="18 rue du Pont Tournant Fictif", cp="79000", ville="Niort",
         type="Appartement", regime="Vide", m2=52, loyer=560, ch=70, annee=2004, dpe="D", pieces=3,
         statut="Loué", achat=118000, tf=830, ass=140, tendue=0, acq="2019-05-12", copro=230),
    dict(id="RIV-A3", soc="SCI-RIVAGE", rue="18 rue du Pont Tournant Fictif", cp="79000", ville="Niort",
         type="Appartement", regime="Vide", m2=47, loyer=520, ch=60, annee=2004, dpe="C", pieces=3,
         statut="En travaux", achat=104000, tf=760, ass=130, tendue=0, acq="2020-01-20", copro=210),
    dict(id="RIV-L1", soc="SCI-RIVAGE", rue="2 place du Marché Couvert Fictif", cp="79000", ville="Niort",
         type="Local commercial", regime="Commercial 3-6-9", m2=72, loyer=1350, ch=150, annee=1930,
         dpe="D", pieces=2, statut="Loué", achat=248000, tf=2150, ass=410, tendue=0,
         acq="2016-04-08", copro=290, indice="ILC"),
    dict(id="RIV-A4", soc="SCI-RIVAGE", rue="7 rue des Lavandières Fictives", cp="79000", ville="Niort",
         type="Appartement", regime="Vide", m2=58, loyer=700, ch=80, annee=2010, dpe="C", pieces=3,
         statut="Loué", achat=151000, tf=990, ass=170, tendue=0, acq="2021-10-01", copro=260,
         gere=True),
    dict(id="ATL-B1", soc="SCI-ATLAS", rue="30 quai des Chantiers Navals Fictifs", cp="44000", ville="Nantes",
         type="Bureaux", regime="Commercial 3-6-9", m2=110, loyer=2200, ch=250, annee=2008,
         dpe="C", pieces=5, statut="Loué", achat=520000, tf=3900, ass=780, tendue=1,
         acq="2019-12-02", copro=520, indice="ILC", mobilier=0),
    dict(id="ATL-L1", soc="SCI-ATLAS", rue="30 quai des Chantiers Navals Fictifs", cp="44000", ville="Nantes",
         type="Local commercial", regime="Commercial 3-6-9", m2=85, loyer=1600, ch=180, annee=2008,
         dpe="B", pieces=2, statut="Loué", achat=360000, tf=2700, ass=560, tendue=1,
         acq="2022-07-14", copro=380, indice="ILC"),
    dict(id="ATL-P1", soc="SCI-ATLAS", rue="30 quai des Chantiers Navals Fictifs", cp="44000", ville="Nantes",
         type="Parking", regime="Vide", m2=13, loyer=110, ch=0, annee=2008, dpe="", pieces=0,
         statut="Loué", achat=21000, tf=130, ass=0, tendue=1, acq="2022-07-14", copro=40),
    dict(id="MAR-M1", soc="P-MARCHETTI", rue="6 rue des Pivoines Fictives", cp="59000", ville="Lille",
         type="Studio", regime="Meublé", m2=27, loyer=540, ch=60, annee=1990, dpe="C", pieces=1,
         statut="Loué", achat=118000, tf=690, ass=120, tendue=1, acq="2023-01-10", copro=190,
         mobilier=9000),
    dict(id="VAR-A1", soc="P-VARENNES", rue="11 rue du Moulin Bleu Fictif", cp="37000", ville="Tours",
         type="Appartement", regime="Vide", m2=61, loyer=650, ch=70, annee=1982, dpe="D", pieces=3,
         statut="Loué", achat=139000, tf=910, ass=150, tendue=0, acq="2018-09-28", copro=260),
    dict(id="VAR-M1", soc="P-VARENNES", rue="4 square des Hirondelles Rêvées Fictives", cp="37000",
         ville="Tours", type="Studio", regime="Meublé", m2=22, loyer=500, ch=50, annee=2015,
         dpe="B", pieces=1, statut="Loué", achat=98000, tf=520, ass=105, tendue=0,
         acq="2024-03-05", copro=170, mobilier=7000),
]

LOCATAIRES = [
    dict(code="LOC-ORM-A1", bien="ORM-A1", nom="Sophie Lenglet", entree="2022-03-15", dg=1,
         scen="ok", jour=3, garant=("Pierre Lenglet", "Physique"), assur="ok",
         tel="06 00 00 01 01"),
    dict(code="LOC-ORM-A2", bien="ORM-A2", nom="Karim Benhamou", co="Nadia Benhamou",
         entree="2023-09-01", dg=1, scen="partiels", jour=5, assur="manquante",
         tel="06 00 00 01 02"),
    dict(code="LOC-ORM-A3", bien="ORM-A3", nom="Julien Maréchal", entree="2024-05-10", dg=1,
         scen="impaye", jour=4, garant=("Mutuelle Caution Fictive", "Morale"), assur="ok",
         tel="06 00 00 01 03"),
    dict(code="LOC-ORM-P1", bien="ORM-P1", nom="Hugo Delaunay", entree="2021-01-01", dg=1,
         scen="ok", jour=2, assur="na", exp_dans_jours=75, tel="06 00 00 01 04"),
    dict(code="LOC-RIV-A1", bien="RIV-A1", nom="Élodie Guérin", co="Mathieu Lambert",
         entree="2020-07-01", dg=1, scen="ok", jour=6, assur="ok", skip_derniere_revision=True,
         tel="06 00 00 02 01"),
    dict(code="LOC-RIV-A2", bien="RIV-A2", nom="Thomas Verdier", entree="2025-02-14", dg=1,
         scen="retard1", jour=5, assur="expiree", tel="06 00 00 02 02"),
    dict(code="LOC-RIV-L1", bien="RIV-L1", nom="Boulangerie Fictive SARL", entree="2021-04-01",
         dg=3, scen="ok", jour=7, garant=("Marc Fictif", "Physique"), assur="ok",
         commercial=True, tel="02 00 00 02 03"),
    dict(code="LOC-RIV-A4", bien="RIV-A4", nom="Inès Carvalho", entree="2023-11-01", dg=1,
         scen="gere", jour=8, assur="ok", tel="06 00 00 02 04"),
    dict(code="LOC-ATL-B1", bien="ATL-B1", nom="Cabinet Moreau Conseil SARL", entree="2022-10-01",
         dg=3, scen="ok", jour=4, assur="ok", commercial=True, tel="02 00 00 03 01"),
    dict(code="LOC-ATL-L1", bien="ATL-L1", nom="Atelier Lumière SAS", entree="2024-01-15", dg=3,
         scen="ok", jour=6, garant=("Banque Fictive du Nord", "Morale"), assur="ok",
         commercial=True, tel="02 00 00 03 02"),
    dict(code="LOC-ATL-P1", bien="ATL-P1", nom="Maxime Duhamel", entree="2023-04-01", dg=1,
         scen="surplus", jour=2, assur="na", tel="06 00 00 03 03"),
    dict(code="LOC-MAR-M1", bien="MAR-M1", nom="Anaïs Fournier", entree=None, dg=2,
         scen="ok", jour=5, assur="ok", exp_dans_jours=40, tel="06 00 00 04 01"),
    dict(code="LOC-VAR-A1", bien="VAR-A1", nom="Romain Pasquier", entree="2022-11-01", dg=1,
         scen="retard2", jour=4, assur="ok", tel="06 00 00 05 01"),
    dict(code="LOC-VAR-M1", bien="VAR-M1", nom="Lina Rousseau", entree="2025-06-01", dg=2,
         scen="ok", jour=3, assur="ok", tel="06 00 00 05 02"),

    dict(code="LOC-ORM-V1", bien="ORM-V1", nom="Clément Aubry", entree="2023-02-01",
         sortie="2025-11-30", dg=1, scen="ok", jour=3, assur="na", sorti=True,
         restitution=dict(retenue_degradations=180.0, retenue_nettoyage=0.0, date="2025-12-22"),
         tel="06 00 00 01 05"),
    dict(code="LOC-RIV-A3", bien="RIV-A3", nom="Manon Leclerc-Petit", entree="2022-06-01",
         sortie="2026-04-30", dg=1, scen="ok", jour=5, assur="na", sorti=True,
         restitution=dict(retenue_degradations=0.0, retenue_nettoyage=0.0, date="2026-05-20"),
         tel="06 00 00 02 05"),
]

FOURNISSEURS = {
    "plombier": ("Plomberie Duvivier & Fils", "Entretien", "Guy Duvivier", "04 00 00 10 01"),
    "electricien": ("Électricité Castellan", "Entretien", "Rémi Castellan", "04 00 00 10 02"),
    "syndic": ("Cabinet Syndic Beaulieu", "Autre", "Mme Beaulieu", "04 00 00 10 03"),
    "gestionnaire": ("Agence Gestimmo Rivage", "Autre", "Pascal Girard", "05 00 00 10 04"),
    "assureur": ("Mutuelle Habitat Fictive", "Assurance", "Service Clients", "09 00 00 10 05"),
}

class _Ctx:
    """Documentation retirée de la version publique."""

    def __init__(self, base, today):
        self.base = base
        self.today = today
        self.rng = random.Random(GRAINE)
        self.n_dep = 0
        self.n_ligne = 0

def _charger_application():
    """Documentation retirée de la version publique."""
    chemin = str(APP_DIR)
    if chemin not in sys.path:
        sys.path.insert(0, chemin)
    import database  # noqa: PLC0415
    from db import core  # noqa: PLC0415
    return database, core

@contextlib.contextmanager
def _uuid_deterministe(rng):
    original = uuid.uuid4

    def _fixe():
        return uuid.UUID(int=rng.getrandbits(128), version=4)

    uuid.uuid4 = _fixe
    try:
        yield
    finally:
        uuid.uuid4 = original

def _conn(base):
    c = sqlite3.connect(base)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c

def _semer_indices(ctx):
    """Documentation retirée de la version publique."""
    from db.loyers import save_indice_irl, ajouter_indice_ilc_ilat  # noqa: PLC0415
    c = _conn(ctx.base)
    derniere = c.execute(
        "SELECT valeur, annee, trimestre FROM indices_irl WHERE type_indice='IRL' "
        "ORDER BY annee DESC, trimestre DESC LIMIT 1").fetchone()
    c.close()
    val = float(derniere["valeur"])
    q_fin, a_fin = (ctx.today.month - 1) // 3 + 1, ctx.today.year
    q, a = int(str(derniere["trimestre"])[1]), int(derniere["annee"])

    c = _conn(ctx.base)
    officielles = c.execute(
        "SELECT trimestre, annee, valeur FROM series_irl_verifiees WHERE territoire='continental' "
        "AND (annee > ? OR (annee = ? AND trimestre > ?)) ORDER BY annee, trimestre",
        (a, a, f"T{q}")).fetchall()
    c.close()
    for o in officielles:
        if (o["annee"], int(o["trimestre"][1])) > (a_fin, q_fin):
            break
        nouv = float(o["valeur"])
        save_indice_irl(o["trimestre"], o["annee"], nouv, round((nouv / val - 1) * 100, 2))
        val, q, a = nouv, int(o["trimestre"][1]), o["annee"]
    while (a, q) < (a_fin, q_fin):
        q += 1
        if q == 5:
            q, a = 1, a + 1
        nouv = round(val * 1.0035, 2)
        save_indice_irl(f"T{q}", a, nouv, round((nouv / val - 1) * 100, 2))
        val = nouv

    val, q, a = 130.00, 1, 2023
    ajouter_indice_ilc_ilat("ILC", 1, 2023, val, 0)
    while (a, q) < (a_fin, q_fin):
        q += 1
        if q == 5:
            q, a = 1, a + 1
        nouv = round(val * 1.0055, 2)
        ajouter_indice_ilc_ilat("ILC", q, a, nouv, round((nouv / val - 1) * 100, 2))
        val = nouv

def _creer_entites_et_biens(ctx, gestionnaire_id):
    from db.fiscal.associes import upsert_associe  # noqa: PLC0415
    from services.comptes_exercices import initialiser_socle_2026_entite  # noqa: PLC0415
    c = _conn(ctx.base)
    for s in SOCIETES:
        c.execute(
            """INSERT INTO societes
               (id_societe, nom_societe, forme_juridique, siren, siret, adresse_siege, rcs,
                capital_social, num_tva, email_gestion, representant_legal, regime_fiscal,
                objet_social, date_creation, duree_societe, date_cloture_exercice, greffe,
                code_ape, nb_parts_total, valeur_nominale_part, assujetti_tva,
                regime_fiscal_2026, mode_suivi_defaut)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (s["id"], s["nom"], s["forme"], s["siren"], "", s["adresse"], "",
             E(s["parts"] * 10) if s["parts"] else 0, s.get("num_tva", ""),
             f"gestion.{s['id'].lower()}@exemple.test", s["rep"], s["regime"],
             "Acquisition et gestion de biens immobiliers (jeu fictif)" if s["parts"] else "",
             "2017-05-02" if s["parts"] else "", 99 if s["parts"] else None, "31/12",
             "Greffe fictif" if s["parts"] else "", "6820B" if s["parts"] else "",
             s["parts"] or None, E(10) if s["parts"] else 0, s["tva"], s["regime26"],
             "suivi_complet"))
    c.commit()
    for b in BIENS:
        adresse = f"{b['rue']}, {b['cp']} {b['ville']}"
        achat = E(b["achat"])
        mobilier = E(b.get("mobilier", 0))
        bati = int((achat - mobilier) * 0.85)
        terrain = achat - mobilier - bati
        gere = 1 if b.get("gere") else 0
        c.execute(
            """INSERT INTO biens
               (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2,
                loyer_hc_base, charges_base, annee_construction, dpe_classe, nb_pieces,
                statut_bien, indice_revision, valeur_achat, taxe_fonciere, assurance_annuelle,
                frais_gestion_pct, interet_emprunt, zone_tendue, date_acquisition,
                valeur_terrain, valeur_bati, valeur_mobilier, duree_amort_bati,
                duree_amort_mobilier, gestion_deleguee, gestionnaire_nom,
                gestionnaire_type_mandat, gestionnaire_date_debut, gestionnaire_commission_pct,
                adresse_numero_rue, adresse_code_postal, adresse_ville, numero_lot)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (b["id"], b["soc"], adresse, b["type"], b["regime"], float(b["m2"]),
             E(b["loyer"]), E(b["ch"]), b["annee"], b["dpe"], b["pieces"], b["statut"],
             b.get("indice", "IRL" if b["type"] not in ("Parking",) else "IRL"), achat,
             E(b["tf"]), E(b["ass"]), 7.0 if gere else 0.0, E(b["achat"] * 0.012),
             b["tendue"], b["acq"], terrain, bati, mobilier, 30, 7, gere,
             FOURNISSEURS["gestionnaire"][0] if gere else "",
             "gestion_locative" if gere else "", "2021-10-01" if gere else "",
             7.0 if gere else 0.0, b["rue"].split(",")[0], b["cp"], b["ville"],
             f"LOT-{b['id'][-2:]}"))
        if gere:
            c.execute(
                """INSERT INTO bien_gestionnaires
                   (id_bien, id_gestionnaire, date_debut_mandat, date_fin_mandat, type_mandat, notes)
                   VALUES (?,?,?,?,?,?)""",
                (b["id"], gestionnaire_id, "2021-10-01", "", "gestion_locative",
                 "Mandat de gestion locative complet (jeu fictif)"))
    c.commit()
    c.close()
    for id_assoc, (soc, nom, qualite, parts) in enumerate(ASSOCIES, start=1):
        upsert_associe(f"ASSO-DEMO-{id_assoc:02d}", soc, nom, qualite, parts,
                       date_entree="2017-05-02", statut="Actif")
    for s in SOCIETES:
        initialiser_socle_2026_entite(s["id"])
    c = _conn(ctx.base)
    for s in SOCIETES:
        c.execute("UPDATE comptes_bancaires SET libelle=?, banque=?, iban_masque=? "
                  "WHERE id_societe=?",
                  (f"Compte courant - {s['nom']}", "Banque Fictive de l'Ouest",
                   "FR76 **** **** **** 0000", s["id"]))
    c.commit()
    c.close()

def _calculer_expiration(loc, entree, bien, today):
    if loc.get("sortie"):
        return date.fromisoformat(loc["sortie"])
    if loc.get("exp_dans_jours"):
        return today + timedelta(days=loc["exp_dans_jours"])
    if loc.get("commercial"):
        return ajouter_annees(entree, 9) - timedelta(days=1)
    pas = 1 if bien["regime"] == "Meublé" else 3
    exp = entree
    while exp < today + timedelta(days=120):
        exp = ajouter_annees(exp, pas)
    return exp

def _creer_locataires(ctx):
    from db.loyers import recalculer_solde_report  # noqa: PLC0415
    c = _conn(ctx.base)
    bien_par_id = {b["id"]: b for b in BIENS}
    for loc in LOCATAIRES:
        bien = bien_par_id[loc["bien"]]
        if loc["entree"] is None:

            fin = ctx.today + timedelta(days=loc["exp_dans_jours"])
            entree = ajouter_annees(fin, -2)
        elif loc["code"] == "LOC-ORM-P1":
            fin = ctx.today + timedelta(days=loc["exp_dans_jours"])
            entree = date.fromisoformat(loc["entree"])
        else:
            entree = date.fromisoformat(loc["entree"])
        exp = _calculer_expiration(loc, entree, bien, ctx.today)
        loc["_entree"], loc["_exp"] = entree, exp
        loyer, charges = E(bien["loyer"]), E(bien["ch"])

        facteur = {"LOC-ORM-A1": 0.97, "LOC-RIV-A1": 0.96, "LOC-VAR-A1": 0.98}.get(loc["code"], 1.0)
        loyer = int(round(loyer * facteur / 100.0)) * 100
        loc["_loyer"] = loyer
        dg = loyer * loc["dg"]
        derniere_rev, trim_ref = "", None

        ref_date = entree
        if entree < date(2025, 1, 1):
            derniere = entree
            while ajouter_annees(derniere, 1) < date(2025, 1, 1):
                derniere = ajouter_annees(derniere, 1)
            ref_date = derniere
            if derniere != entree:
                derniere_rev = derniere.isoformat()
        q, a = trimestre_precedent(ref_date)
        trim_ref = f"T{q}-{a}"
        assur = {"nom": "", "num": "", "debut": "", "fin": "", "ok": 0, "att": ""}
        if loc["assur"] == "ok":
            assur = {"nom": "Assurance Habitat Fictive", "num": f"HAB-{loc['code'][-6:]}",
                     "debut": ajouter_mois(premier_du_mois(ctx.today), -7).isoformat(),
                     "fin": ajouter_mois(premier_du_mois(ctx.today), 5).isoformat(),
                     "ok": 1, "att": ajouter_mois(premier_du_mois(ctx.today), -7).isoformat()}
        elif loc["assur"] == "expiree":
            assur = {"nom": "Assurance Habitat Fictive", "num": "HAB-VERDIER",
                     "debut": ajouter_mois(ctx.today, -13).isoformat(),
                     "fin": (ctx.today - timedelta(days=20)).isoformat(),
                     "ok": 1, "att": ajouter_mois(ctx.today, -13).isoformat()}
        g_nom, g_type = loc.get("garant", ("", "Physique"))
        nom_id = loc["nom"].lower().replace(" ", ".").replace("'", "")
        nom_id = "".join(ch for ch in unicodedata.normalize("NFD", nom_id)
                         if unicodedata.category(ch) != "Mn")
        c.execute(
            """INSERT INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact, telephone,
                date_entree_bail, date_expiration_bail, trimestre_irl_ref, renouvellement_tacite,
                loyer_hc_bail, charges_bail, depot_garantie, nb_mois_dg, loyer_hc_indexe,
                variation_pct, consentement_email, statut_locataire, notes,
                periodicite_revision, solde_ouverture, periodicite_quittance,
                garant_nom, garant_email, garant_telephone, garant_adresse, garant_type,
                desactiver_alerte_email, date_derniere_revision, type_charges,
                assurance_nom, assurance_numero_contrat, assurance_date_debut,
                assurance_date_fin, assurance_attestation_ok, date_attestation_assurance,
                charges_actuelles, co_titulaire_nom, indice_type_commercial, jour_limite_paiement)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (loc["code"], loc["bien"], loc["nom"], f"{nom_id}@exemple.test", loc["tel"],
             entree.isoformat(), exp.isoformat(), trim_ref,

             0 if loc.get("sorti") else 1, loyer, E(bien["ch"]), dg,
             float(loc["dg"]), loyer, 0.0, 1, "Actif", "Locataire fictif (jeu de démonstration)",
             "Annuelle", 0, "Mensuelle", g_nom,
             f"garant.{nom_id}@exemple.test" if g_nom else "", "06 00 00 99 99" if g_nom else "",
             "Adresse fictive du garant" if g_nom else "", g_type, 0, derniere_rev, "Provision",
             assur["nom"], assur["num"], assur["debut"], assur["fin"], assur["ok"], assur["att"],
             E(bien["ch"]), loc.get("co", ""), "ILC" if loc.get("commercial") else "ILC",

             None if loc["code"] == "LOC-ORM-P1" else (1 if loc.get("commercial") else 5)))
    c.commit()
    c.close()
    for loc in LOCATAIRES:
        recalculer_solde_report(loc["code"])

def _creer_baux_et_occupation(ctx):
    from db.gestion import creer_bail_depuis_locataire  # noqa: PLC0415
    bien_par_id = {b["id"]: b for b in BIENS}
    for loc in LOCATAIRES:
        bien = bien_par_id[loc["bien"]]
        creer_bail_depuis_locataire(
            loc["code"], loc["_entree"].isoformat(), loc["_exp"].isoformat(),
            loyer_hc_bail=loc["_loyer"], charges_bail=E(bien["ch"]),
            depot_garantie_bail=loc["_loyer"] * loc["dg"], regime_location=bien["regime"])
    c = _conn(ctx.base)
    for loc in LOCATAIRES:
        bien = bien_par_id[loc["bien"]]
        c.execute(
            """INSERT INTO historique_occupation
               (id_bien, id_locataire, date_debut, date_fin, type_bail, loyer_initial, motif_fin, notes)
               VALUES (?,?,?,?,?,?,?,?)""",
            (loc["bien"], loc["code"], loc["_entree"].isoformat(),
             loc["sortie"] if loc.get("sortie") else None, bien["regime"], loc["_loyer"],
             "Congé donné par le locataire" if loc.get("sortie") else "", ""))
        if loc.get("sorti"):
            c.execute("UPDATE baux SET statut='Expiré' WHERE id_locataire=?", (loc["code"],))
    c.commit()
    c.close()

def _generer_flux_avant_2026(ctx, mois):
    """Documentation retirée de la version publique."""
    from db.loyers import (calculer_prorata_loyer, get_montants_appel_locataire,  # noqa: PLC0415
                           calculer_solde_comptable, recalculer_solde_report)
    c = _conn(ctx.base)
    locs = c.execute(
        """SELECT l.* FROM locataires l LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
           WHERE l.statut_locataire='Actif' AND COALESCE(b.gestion_deleguee,0)=0""").fetchall()
    for loc in locs:
        ld = dict(loc)
        if c.execute("SELECT 1 FROM flux_financiers WHERE id_locataire=? AND mois_facturation=?",
                     (ld["id_locataire"], mois)).fetchone():
            continue
        if ld["date_entree_bail"][:7] and mois < ld["date_entree_bail"][:7]:
            continue
        if ld["date_expiration_bail"][:7] and mois > ld["date_expiration_bail"][:7]:
            continue
        prorata = calculer_prorata_loyer(ld, mois)
        if prorata.get("appliquer"):
            loyer, charges = prorata["loyer_prorata"], prorata["charges_prorata"]

            total = loyer + charges
            note = f"Prorata {prorata['detail']}"
        else:
            loyer, charges = get_montants_appel_locataire(ld)
            total, note = loyer + charges, "Généré automatiquement"
        dernier = c.execute(
            "SELECT solde_comptable FROM flux_financiers WHERE id_locataire=? "
            "AND mois_facturation<? AND archive=0 ORDER BY mois_facturation DESC LIMIT 1",
            (ld["id_locataire"], mois)).fetchone()
        report = dernier["solde_comptable"] if dernier else 0
        non_ecrete = total + report
        ajuste = max(0, non_ecrete)
        id_t = f"Q-{mois}-{ld['id_locataire']}"
        c.execute(
            """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,
                charges_appelees, total_appele, total_encaisse_reel, date_encaissement,
                solde_comptable, statut_paiement, type_document, numero_quittance,
                notes_paiement, rapproche, report_mois_precedent)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (id_t, mois, ld["id_locataire"], loyer, charges, ajuste, 0, "",
             calculer_solde_comptable(non_ecrete, 0), "En attente", "Quittance", id_t,
             note if not report else f"{note} | Report {report/100:+.2f} €", 0, report))
        c.commit()
        recalculer_solde_report(ld["id_locataire"])
    c.close()

def _payer_comme_le_bailleur(ajouter_paiement_detail, id_transaction, *args, **kwargs):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde  # noqa: PLC0415
    from db.depenses_rattachement import jeton_question  # noqa: PLC0415
    from db.garde_gestes import QuestionExerciceDeclare, _cle_reponse  # noqa: PLC0415
    try:
        return ajouter_paiement_detail(id_transaction, *args, **kwargs)
    except QuestionExerciceDeclare as question:
        reponses = {}
        for touche in question.decision['touchees']:
            if touche['etat'] == garde.ETAT_PRESCRITE:
                continue
            permises = {code for code, _ in garde.question_de(touche)['choix']}
            reponse = (garde.REPONSE_DEJA_COMPTE if garde.REPONSE_DEJA_COMPTE in permises
                       else garde.REPONSE_NE_SAIT_PAS)
            reponses['reponse__' + _cle_reponse(touche)] = reponse
            reponses['jeton__' + _cle_reponse(touche)] = jeton_question(touche)
        return ajouter_paiement_detail(id_transaction, *args, reponses=reponses, **kwargs)

def _appliquer_paiements(ctx, mois, banque):
    """Documentation retirée de la version publique."""
    from db.loyers import ajouter_paiement_detail, rapprocher_ligne_bancaire_manuellement  # noqa: PLC0415
    courant = mois_str(ctx.today)
    precedent = mois_str(ajouter_mois(premier_du_mois(ctx.today), -1))
    c = _conn(ctx.base)
    flux_mois = c.execute(
        """SELECT f.*, b.id_societe, l.identite_complete FROM flux_financiers f
           JOIN locataires l ON l.id_locataire=f.id_locataire
           JOIN biens b ON b.id_bien=l.id_bien_affecte
           WHERE f.mois_facturation=? ORDER BY f.id_locataire""", (mois,)).fetchall()
    c.close()
    loc_par_code = {l["code"]: l for l in LOCATAIRES}
    y, mth = int(mois[:4]), int(mois[5:7])
    ge_trois_mois = premier_du_mois(ctx.today) <= ajouter_mois(date(y, mth, 1), 3)

    def jour_valide(j):
        return date(y, mth, min(j, calendar.monthrange(y, mth)[1]))

    for f in flux_mois:
        loc = loc_par_code[f["id_locataire"]]
        du = int(f["total_appele"]) - int(f["total_encaisse_reel"])
        if du <= 0:
            continue
        scen = loc["scen"]
        paiements = []
        jour = loc["jour"]
        if ctx.rng.random() < 0.07 and scen in ("ok", "gere"):
            jour = ctx.rng.randint(12, 19)
        if scen in ("ok", "gere"):
            paiements = [(jour_valide(jour), du, False)]
        elif scen == "retard1":
            if mois < courant:
                paiements = [(jour_valide(jour), du, False)]
        elif scen == "retard2":
            if mois < precedent:
                paiements = [(jour_valide(jour), du, False)]
        elif scen == "impaye":
            if mois <= "2026-03":
                paiements = [(jour_valide(jour), du, False)]
        elif scen == "partiels":
            if mois in ("2025-06", "2026-03", "2026-07"):
                premier = int(round(du * 0.5))
                paiements = [(jour_valide(5), premier, False), (jour_valide(24), du - premier, False)]
            elif mois == courant:
                paiements = [(jour_valide(5), int(round(du * 0.5)), False)]
            else:
                paiements = [(jour_valide(jour), du, False)]
        elif scen == "surplus":
            if mois == courant:
                paiements = [(jour_valide(jour), du + E(80), True)]
            else:
                paiements = [(jour_valide(jour), du, False)]
        for d_pay, montant, trop in paiements:
            if d_pay > ctx.today or montant <= 0:
                continue
            via_banque = (len(paiements) == 1 and not trop and ge_trois_mois
                          and ctx.rng.random() < 0.75 and f["id_societe"] in banque)
            if via_banque:
                ctx.n_ligne += 1
                id_ligne = f"BQ-DEMO-{ctx.n_ligne:05d}"
                cc = _conn(ctx.base)
                cpt = banque[f["id_societe"]]
                cc.execute(
                    """INSERT INTO releve_bancaire
                       (id_ligne, date_operation, libelle, montant, sens, id_compte, id_exercice,
                        id_transaction_matched, statut, notes, reference_banque, id_transaction,
                        id_societe, hash_ligne)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (id_ligne, d_pay.isoformat(), f"VIR {loc['nom'].upper()} LOYER {mois}", montant,
                     "credit", cpt["compte"], cpt["exercice"], "", "Non rapproché",
                     "Relevé fictif", f"REF-{ctx.n_ligne:06d}", "", f["id_societe"],
                     f"demo-hash-{ctx.n_ligne:06d}"))
                cc.commit()
                cc.close()
                rapprocher_ligne_bancaire_manuellement(id_ligne, f["id_transaction"])
            else:

                _payer_comme_le_bailleur(
                    ajouter_paiement_detail,
                    f["id_transaction"], d_pay.isoformat(), montant,
                    mode=ctx.rng.choice(["Virement", "Virement", "Prélèvement", "Chèque"]),
                    reference=f"PAY-{mois}-{loc['code'][-6:]}",
                    autoriser_trop_percu=trop, autoriser_date_future=True)

def _revision_irl_habitation(ctx, c, loc, d_rev, row, regime_bien):
    """Documentation retirée de la version publique."""
    from db.revision_irl import appliquer_revision, calculer_revision  # noqa: PLC0415
    from routes.locatif.revisions import _try_marquer_provenance_revision  # noqa: PLC0415
    entree = loc["_entree"]
    premiere = ajouter_annees(entree, 1)
    q_ref = int(str(row["trimestre_irl_ref"]).split("-")[0][1])
    annee_premiere = trimestre_precedent(premiere)[1]
    duree = 1 if str(regime_bien).lower().startswith("meubl") else 3
    derniere_conclusion = entree
    while ajouter_annees(derniere_conclusion, duree) <= d_rev:
        derniere_conclusion = ajouter_annees(derniere_conclusion, duree)
    c.execute(
        "INSERT OR REPLACE INTO contrats_revision_irl (id_locataire, clause, territoire, trimestre, "
        "premiere_echeance, premiere_annee_indice, date_contrat_regime, date_demande, source_contrat, "
        "source_notification) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (loc["code"], 1, "continental", f"T{q_ref}", premiere.isoformat(), annee_premiere,
         derniere_conclusion.isoformat(), d_rev.isoformat(),
         "Bail fictif du jeu de démonstration, clause de révision annuelle (IRL)",
         f"Notification fictive du {d_rev.isoformat()} (jeu de démonstration)"))
    c.commit()
    try:
        p = calculer_revision(c, loc["code"], d_rev)
        c.execute("BEGIN IMMEDIATE")
        appliquer_revision(c, loc["code"], p["empreinte"], d_rev)
        c.commit()
    except ValueError:

        c.rollback()
        return
    _try_marquer_provenance_revision(loc["code"], p["date_effet"], p["variation_pct"])

def _revisions_du_mois(ctx, mois_dt):
    """Documentation retirée de la version publique."""
    c = _conn(ctx.base)
    biens = {b["id"]: b for b in BIENS}
    for loc in LOCATAIRES:
        if loc.get("sorti") and loc["_exp"] < mois_dt:
            continue
        entree = loc["_entree"]
        d_rev = ajouter_annees(entree, mois_dt.year - entree.year)
        if d_rev.year != mois_dt.year or d_rev.month != mois_dt.month:
            continue
        if entree.year >= mois_dt.year or d_rev > ctx.today or d_rev < date(2025, 1, 1):
            continue
        if loc.get("skip_derniere_revision") and d_rev.year == ctx.today.year:
            continue
        if loc.get("sortie") and d_rev > date.fromisoformat(loc["sortie"]):
            continue
        row = c.execute("SELECT loyer_hc_indexe, loyer_hc_bail, trimestre_irl_ref "
                        "FROM locataires WHERE id_locataire=?", (loc["code"],)).fetchone()
        if not loc.get("commercial"):
            _revision_irl_habitation(ctx, c, loc, d_rev, row, biens[loc["bien"]].get("regime", "Vide"))
            continue

        continue
    c.close()

def _construire_loyers(ctx):
    from db.loyers import generer_flux_mensuels  # noqa: PLC0415
    c = _conn(ctx.base)
    banque = {}
    for r in c.execute("SELECT id_societe, id_compte FROM comptes_bancaires").fetchall():
        banque[r["id_societe"]] = {"compte": r["id_compte"], "exercice": ""}
    for r in c.execute("SELECT id_societe, id_exercice FROM exercices_comptables").fetchall():
        if r["id_societe"] in banque:
            banque[r["id_societe"]]["exercice"] = r["id_exercice"]
    c.close()
    mois_tous = liste_mois(date(2025, 1, 1), ctx.today)
    for md in mois_tous:
        m = mois_str(md)
        if m < "2026-01":
            _generer_flux_avant_2026(ctx, m)
        else:
            generer_flux_mensuels(m)
        _appliquer_paiements(ctx, m, banque)
        _revisions_du_mois(ctx, md)
    c = _conn(ctx.base)
    for loc in LOCATAIRES:
        if loc.get("sorti"):
            c.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire=?",
                      (loc["code"],))
    c.commit()
    c.close()

def _creer_acteurs_et_contrats(ctx):
    """Documentation retirée de la version publique."""
    from db.fournisseurs import add_fournisseur, add_contrat  # noqa: PLC0415
    from db.syndics import insert_syndic  # noqa: PLC0415
    ids = {}
    for cle, (nom, famille, contact, tel) in FOURNISSEURS.items():
        ids[cle] = add_fournisseur({
            "nom": nom, "famille": famille, "contact_principal": contact, "telephone": tel,
            "email": f"contact.{cle}@exemple.test", "notes": "Fournisseur fictif"})
    t = ctx.today
    contrats = [
        dict(f="assureur", id_societe="SCI-ORMES", objet="Assurance propriétaire non occupant",
             reference="PNO-ORMES-01", debut=ajouter_annees(t, -3).isoformat(),
             ech=(t + timedelta(days=80)).isoformat(), preavis=30, tacite=1, montant=E(1280)),
        dict(f="assureur", id_societe="P-MARCHETTI", id_bien="MAR-M1",
             objet="Assurance PNO meublé", reference="PNO-MAR-01",
             debut=ajouter_annees(t, -2).isoformat(), ech=(t + timedelta(days=230)).isoformat(),
             preavis=60, tacite=1, montant=E(168)),
        dict(f="plombier", id_bien="RIV-A1", id_societe="SCI-RIVAGE",
             objet="Entretien annuel chaudière", reference="ENT-CHAUD-01",
             debut=ajouter_annees(t, -2).isoformat(), ech=(t + timedelta(days=200)).isoformat(),
             preavis=30, tacite=1, montant=E(185)),
        dict(f="electricien", id_bien="ATL-B1", id_societe="SCI-ATLAS",
             objet="Vérification électrique annuelle", reference="ELEC-ATL-01",
             debut=ajouter_annees(t, -1).isoformat(), ech=(t + timedelta(days=150)).isoformat(),
             preavis=30, tacite=0, montant=E(240)),
        dict(f="syndic", id_societe="SCI-ORMES", id_bien="ORM-A1",
             objet="Mandat de syndic de copropriété", reference="SYN-ORM-01",
             debut=ajouter_annees(t, -4).isoformat(), ech=(t + timedelta(days=320)).isoformat(),
             preavis=90, tacite=1, montant=E(1650)),
        dict(f="gestionnaire", id_bien="RIV-A4", id_societe="SCI-RIVAGE",
             objet="Mandat de gestion locative", reference="MGL-RIV-A4",
             debut="2021-10-01", ech=(t + timedelta(days=400)).isoformat(), preavis=90,
             tacite=1, montant=E(700 * 12 * 0.07)),
    ]
    for ct in contrats:
        add_contrat({
            "id_fournisseur": ids[ct["f"]], "id_societe": ct.get("id_societe", ""),
            "id_bien": ct.get("id_bien", ""), "objet": ct["objet"], "reference": ct["reference"],
            "date_debut": ct["debut"], "date_echeance": ct["ech"], "preavis_jours": ct["preavis"],
            "reconduction_tacite": "1" if ct["tacite"] else "0",
            "montant_annuel_cents": ct["montant"], "statut": "Actif"})

    syndic_a = insert_syndic({
        "nom": "Cabinet Syndic Beaulieu", "forme_juridique": "SAS", "contact_principal": "Mme Beaulieu",
        "telephone": "04 00 00 10 03", "email": "contact.syndic@exemple.test",
        "adresse": "10 rue des Ormes Fictifs, 99003 Fictiville", "statut": "Actif",
        "date_debut_relation": "2018-06-15", "honoraires_syndic_annuel_centimes": E(1650)})
    syndic_b = insert_syndic({
        "nom": "Syndic Atlantique Gestion", "forme_juridique": "SARL", "contact_principal": "M. Le Gall",
        "telephone": "02 00 00 10 06", "email": "contact.syndic2@exemple.test",
        "adresse": "4 quai des Chartrons Imaginaires, 44000 Nantes", "statut": "Actif",
        "date_debut_relation": "2019-12-02", "honoraires_syndic_annuel_centimes": E(2100)})
    c = _conn(ctx.base)
    for b in BIENS:
        if not b["copro"]:
            continue
        syn = syndic_a if b["soc"] in ("SCI-ORMES", "P-MARCHETTI", "P-VARENNES") else syndic_b
        c.execute("INSERT INTO bien_syndics (id_bien, id_syndic, date_debut, date_fin, notes) "
                  "VALUES (?,?,?,?,?)", (b["id"], syn, b["acq"], "", "Copropriété fictive"))
    c.commit()
    c.close()
    return ids, syndic_a, syndic_b

def _creer_gestionnaire(ctx):
    from db.gestionnaires import insert_gestionnaire  # noqa: PLC0415
    nom, _fam, contact, tel = FOURNISSEURS["gestionnaire"]
    return insert_gestionnaire({
        "nom": nom, "forme_juridique": "SAS", "contact_principal": contact,
        "contact_fonction": "Directeur d'agence", "telephone": tel,
        "email": "contact.gestionnaire@exemple.test",
        "adresse": "12 place du Commerce Imaginaire, 79000 Niort",
        "taux_honoraires_pct": 7.0, "date_debut_relation": "2021-10-01", "statut": "Actif",
        "notes": "Gestionnaire fictif"})

def _dep(ctx, c, d, categorie, libelle, montant, soc, bien, fournisseur, sous="", recup=0,
         ref=""):
    if d > ctx.today:
        return
    ctx.n_dep += 1
    c.execute(
        """INSERT INTO depenses
           (id_depense, date_depense, categorie, sous_categorie, libelle, montant, id_societe,
            id_bien, fournisseur, reference, notes, rapproche, id_ligne_bancaire, recuperable)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (f"DEP-DEMO-{ctx.n_dep:05d}", d.isoformat(), categorie, sous, libelle, montant, soc, bien,
         fournisseur, ref, "Dépense fictive", 0, "", recup))

def _creer_depenses_et_travaux(ctx):
    t = ctx.today
    c = _conn(ctx.base)
    biens = {b["id"]: b for b in BIENS}

    for b in BIENS:
        if not b["copro"]:
            continue
        syn = ("Cabinet Syndic Beaulieu"
               if b["soc"] in ("SCI-ORMES", "P-MARCHETTI", "P-VARENNES")
               else "Syndic Atlantique Gestion")
        for annee in (2025, 2026):
            for mois in (1, 4, 7, 10):
                montant = E(b["copro"] * (1.0 if annee == 2025 else 1.04))
                _dep(ctx, c, date(annee, mois, 1), "Charges de copropriété",
                     f"Appel de fonds T{(mois-1)//3+1} {annee} - lot {b['id']}", montant,
                     b["soc"], b["id"], syn, sous="Appel de fonds", recup=0,
                     ref=f"AF-{annee}-{(mois-1)//3+1}-{b['id']}")

    for b in BIENS:
        for annee in (2025, 2026):
            _dep(ctx, c, min(date(annee, 10, 10), t), "Taxe foncière",
                 f"Taxe foncière {annee} - {b['id']}", E(b["tf"] * (1.0 if annee == 2025 else 1.03)),
                 b["soc"], b["id"], "Direction des finances publiques (fictive)",
                 ref=f"TF-{annee}-{b['id']}") if (annee == 2025 or t >= date(2026, 10, 10)) else None
            if b["ass"]:
                _dep(ctx, c, date(annee, 3, 1), "Assurance", f"Assurance PNO {annee} - {b['id']}",
                     E(b["ass"] * (1.0 if annee == 2025 else 1.05)), b["soc"], b["id"],
                     FOURNISSEURS["assureur"][0], ref=f"PNO-{annee}-{b['id']}")

    for md in liste_mois(date(2025, 1, 1), t):
        _dep(ctx, c, date(md.year, md.month, 10), "Frais de gestion",
             f"Honoraires de gestion {mois_str(md)} - RIV-A4", E(700 * 0.07 + 80 * 0.07),
             "SCI-RIVAGE", "RIV-A4", FOURNISSEURS["gestionnaire"][0], ref=f"HG-{mois_str(md)}")

    for annee in (2025, 2026):
        _dep(ctx, c, date(annee, 3, 20), "Honoraires (comptable / avocat)",
             f"Honoraires d'expertise comptable {annee} - SCI à l'IS", E(1800), "SCI-ATLAS", "",
             "Cabinet Comptable Fictif")
        _dep(ctx, c, date(annee, 3, 25), "Honoraires (comptable / avocat)",
             f"Honoraires de comptabilité LMNP {annee}", E(450), "P-MARCHETTI", "",
             "Cabinet Comptable Fictif")
        for mois in (3, 6, 9, 12):
            _dep(ctx, c, date(annee, mois, 28), "Frais bancaires",
                 f"Frais de tenue de compte T{(mois-1)//3+1} {annee}", E(36), "SCI-ATLAS", "",
                 "Banque Fictive de l'Ouest")

    _dep(ctx, c, date(2026, 3, 30), "Honoraires (comptable / avocat)",
         "Honoraires d'expertise comptable 2026 - SCI Les Trois Ormes", E(520), "SCI-ORMES", "",
         "Cabinet Comptable Fictif")

    travaux = [
        ("TRV-DEMO-01", "RIV-A3", "2026-05-04", "", "Rénovation complète avant relocation",
         FOURNISSEURS["electricien"][0], 18500, "Amélioration", "En cours", 0, 0, 10),
        ("TRV-DEMO-02", "MAR-M1", "2025-09-08", "2025-10-17", "Création d'une salle d'eau neuve",
         "Entreprise Bâti-Sud Fictive", 4800, "Amélioration", "Terminé", 1, 1, 10),
        ("TRV-DEMO-03", "MAR-M1", "2026-02-10", "2026-02-10", "Remplacement du chauffe-eau",
         FOURNISSEURS["plombier"][0], 640, "Entretien", "Terminé", 1, 0, 0),
        ("TRV-DEMO-04", "ORM-A2", "2026-02-14", "2026-02-20", "Réparation fuite et remise en état",
         FOURNISSEURS["plombier"][0], 410, "Entretien", "Terminé", 1, 0, 0),
        ("TRV-DEMO-05", "VAR-A1", "2025-07-02", "2025-07-03", "Mise aux normes tableau électrique",
         FOURNISSEURS["electricien"][0], 1150, "Réparation", "Terminé", 1, 0, 0),
        ("TRV-DEMO-06", "ORM-A1", "2025-04-22", "2025-04-30", "Peinture des pièces de vie",
         "Peintures Delmas Fictives", 2100, "Entretien", "Terminé", 1, 0, 0),
        ("TRV-DEMO-07", "ATL-B1", "2026-06-15", "2026-06-20", "Remplacement climatisation bureaux",
         "Froid Atlantique Fictif", 5900, "Amélioration", "Terminé", 1, 1, 10),
    ]
    for tid, bien, deb, fin, desc, presta, ht, typ, statut, deduc, amort, duree in travaux:
        ttc = int(round(ht * 1.10)) if typ != "Amélioration" else int(round(ht * 1.20))
        c.execute(
            """INSERT INTO travaux
               (id_travaux, id_bien, date_debut, date_fin, description, prestataire, montant_ht,
                montant_ttc, type_travaux, statut, deductible, notes, amortissable,
                duree_amort_travaux, taux_tva)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (tid, bien, deb, fin, desc, presta, E(ht), E(ttc), typ, statut, deduc,
             "Travaux fictifs", amort, duree, 20 if typ == "Amélioration" else 10))
        d_dep = date.fromisoformat(fin or deb)
        if statut == "Terminé" or (statut == "En cours" and d_dep <= t):
            _dep(ctx, c, d_dep, "Travaux / Entretien", desc, E(ttc), biens[bien]["soc"], bien,
                 presta, sous=typ, ref=tid)

    for annee in (2025, 2026):
        for mois in (3, 6, 9, 12):
            _dep(ctx, c, date(annee, mois, 5), "Intérêts d'emprunt",
                 f"Intérêts d'emprunt T{(mois-1)//3+1} {annee} - SCI Rivage Nord", E(620),
                 "SCI-RIVAGE", "", "Banque Fictive de l'Ouest")
    c.commit()
    c.close()

def _creer_amortissements(ctx):
    from db.fiscal.amortissements import initialiser_amortissements_bien  # noqa: PLC0415
    for b in BIENS:
        if b["soc"] in ("SCI-ATLAS", "P-MARCHETTI"):
            initialiser_amortissements_bien(b["id"])

def _creer_regularisations(ctx):
    from db.loyers import (sauvegarder_regularisations_groupees, save_regularisation_lignes,  # noqa: PLC0415
                           calcul_charges_appelees)
    c = _conn(ctx.base)

    faites = ["LOC-ORM-A1", "LOC-RIV-A1", "LOC-RIV-L1", "LOC-VAR-A1"]
    a_faire = ["LOC-RIV-A2", "LOC-MAR-M1", "LOC-ORM-A2"]
    for code in faites:
        appelees = int(calcul_charges_appelees(code, 2025) or 0)
        if appelees <= 0:
            appelees = E(12 * (next(b["ch"] for b in BIENS if b["id"] == code[4:])))
        total_syndic = int(appelees * 1.6)
        lignes = [
            dict(poste="Eau froide et chaude", montant_total_syndic=int(total_syndic * 0.30),
                 quote_part_locataire=int(appelees * 0.31), recuperable=1),
            dict(poste="Chauffage collectif", montant_total_syndic=int(total_syndic * 0.35),
                 quote_part_locataire=int(appelees * 0.40), recuperable=1),
            dict(poste="Entretien parties communes", montant_total_syndic=int(total_syndic * 0.20),
                 quote_part_locataire=int(appelees * 0.24), recuperable=1),
            dict(poste="Honoraires du syndic", montant_total_syndic=int(total_syndic * 0.15),
                 quote_part_locataire=int(appelees * 0.12), recuperable=0),
        ]
        reel = sum(l["quote_part_locataire"] for l in lignes if l["recuperable"])
        id_reg = f"REG-2025-{code}"
        sauvegarder_regularisations_groupees(2025, [dict(
            id_locataire=code, id_reg=id_reg, charges_reelles=reel, charges_appelees=appelees,
            statut="Régularisé", notes="Régularisation 2025 réalisée (jeu fictif)")])
        save_regularisation_lignes(id_reg, lignes)
        c.execute("UPDATE regularisations_charges SET date_reg=?, total_decompte_syndic=? "
                  "WHERE id_reg=?", ("2026-03-18", total_syndic, id_reg))
        c.commit()
    for code in a_faire:
        appelees = int(calcul_charges_appelees(code, 2025) or 0)
        if appelees <= 0:
            continue
        sauvegarder_regularisations_groupees(2025, [dict(
            id_locataire=code, id_reg=f"REG-2025-{code}", charges_reelles=int(appelees * 1.08),
            charges_appelees=appelees, statut="A régulariser",
            notes="À finaliser : décompte du syndic reçu, restitution à calculer")])
    c.commit()
    c.close()

def _creer_banque_a_rapprocher(ctx):
    """Documentation retirée de la version publique."""
    c = _conn(ctx.base)
    t = ctx.today
    comptes = {r["id_societe"]: r for r in c.execute(
        "SELECT cb.id_societe, cb.id_compte, ex.id_exercice FROM comptes_bancaires cb "
        "LEFT JOIN exercices_comptables ex ON ex.id_societe=cb.id_societe").fetchall()}
    lignes = [
        ("SCI-ORMES", t - timedelta(days=9), "PRLV MUTUELLE HABITAT FICTIVE PNO", -E(106.67), "debit"),
        ("SCI-ORMES", t - timedelta(days=6), "CB PLOMBERIE DUVIVIER", -E(240), "debit"),
        ("SCI-RIVAGE", t - timedelta(days=12), "PRLV AGENCE GESTIMMO RIVAGE HONORAIRES", -E(54.6), "debit"),
        ("SCI-RIVAGE", t - timedelta(days=4), "VIR AGENCE GESTIMMO RIVAGE REVERSEMENT", E(725.4), "credit"),
        ("SCI-ATLAS", t - timedelta(days=15), "PRLV CABINET SYNDIC BEAULIEU AF T4", -E(520), "debit"),
        ("SCI-ATLAS", t - timedelta(days=7), "VIR DIVERS REMBOURSEMENT TAXE", E(133.5), "credit"),
        ("P-MARCHETTI", t - timedelta(days=8), "PRLV ENERGIE CLAIRE ELECTRICITE", -E(48.2), "debit"),
        ("P-VARENNES", t - timedelta(days=5), "CB QUINCAILLERIE DU PORT", -E(87.4), "debit"),
    ]
    for soc, d, libelle, montant, sens in lignes:
        ctx.n_ligne += 1
        c.execute(
            """INSERT INTO releve_bancaire
               (id_ligne, date_operation, libelle, montant, sens, id_compte, id_exercice,
                id_transaction_matched, statut, notes, reference_banque, id_transaction,
                id_societe, hash_ligne)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (f"BQ-DEMO-{ctx.n_ligne:05d}", d.isoformat(), libelle, montant, sens,
             comptes[soc]["id_compte"], comptes[soc]["id_exercice"] or "", "", "Non rapproché",
             "Relevé fictif", f"REF-{ctx.n_ligne:06d}", "", soc, f"demo-hash-{ctx.n_ligne:06d}"))
    c.commit()
    c.close()

def _creer_gestion_deleguee(ctx, gest_id):
    """Documentation retirée de la version publique."""
    c = _conn(ctx.base)
    for md in liste_mois(date(2025, 1, 1), ajouter_mois(premier_du_mois(ctx.today), -1)):
        brut = E(780)
        hono = int(round(brut * 0.07))
        d_vers = ajouter_mois(md, 1).replace(day=10)
        if d_vers > ctx.today:
            continue
        c.execute(
            """INSERT INTO versements_gestionnaire
               (id_versement, id_bien, id_locataire, date_versement, periode_debut, periode_fin,
                loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues, montant_net_recu,
                gestionnaire_nom, notes, date_import, motif_ecart, id_gestionnaire)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (f"VG-DEMO-{mois_str(md)}", "RIV-A4", "LOC-RIV-A4", d_vers.isoformat(),
             md.isoformat(), md.replace(day=calendar.monthrange(md.year, md.month)[1]).isoformat(),
             brut, hono, 0, brut - hono, FOURNISSEURS["gestionnaire"][0],
             "Versement fictif", d_vers.isoformat(), "", gest_id))
    c.commit()
    c.close()

def _creer_sorties(ctx):
    """Documentation retirée de la version publique."""
    c = _conn(ctx.base)
    for loc in LOCATAIRES:
        if not loc.get("sorti"):
            continue
        r = loc["restitution"]
        depot = loc["_loyer"] * loc["dg"]
        retenues = E(r["retenue_degradations"]) + E(r["retenue_nettoyage"])
        c.execute(
            """INSERT INTO restitutions_dg
               (id_restitution, id_locataire, date_restitution, depot_initial, retenue_loyers,
                retenue_degradations, retenue_nettoyage, retenue_autres, montant_restitue, notes,
                statut, montant_dg, deductions, motif_deductions, date_remise_cles,
                presence_degradations, penalite_retard, nb_mois_retard)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (f"DG-DEMO-{loc['code'][-6:]}", loc["code"], r["date"], depot, 0,
             E(r["retenue_degradations"]), E(r["retenue_nettoyage"]), 0, depot - retenues,
             "Restitution fictive", "Restitué", depot, retenues,
             "Remise en état (peinture, sol)" if retenues else "", loc["sortie"],
             1 if retenues else 0, 0, 0))
    c.commit()
    c.close()

def _creer_vie_courante(ctx):
    """Documentation retirée de la version publique."""
    from db.gestion import (ouvrir_contentieux, escalader_contentieux,  # noqa: PLC0415
                            ajouter_action_contentieux, ajouter_communication,
                            ajouter_entretien_bien)
    t = ctx.today
    c = _conn(ctx.base)
    du = c.execute(
        "SELECT COALESCE(SUM(loyer_hc_appele+charges_appelees-total_encaisse_reel),0) AS d "
        "FROM flux_financiers WHERE id_locataire='LOC-ORM-A3' AND archive=0").fetchone()["d"]
    c.close()
    id_c = ouvrir_contentieux("LOC-ORM-A3", int(du), "Loyers impayés depuis avril - dossier fictif")
    escalader_contentieux(id_c)
    ajouter_action_contentieux(id_c, "Mise en demeure",
                               "Lettre recommandée de mise en demeure envoyée (fictive)", 0)
    for loc_id, objet in (("LOC-RIV-A2", "Relance loyer du mois"),
                          ("LOC-VAR-A1", "Relance loyers de septembre et octobre"),
                          ("LOC-ORM-A3", "Mise en demeure de payer")):
        ajouter_communication(loc_id, "Relance", objet, "Courrier fictif de relance.", "")
    ajouter_entretien_bien("RIV-A1", "Entretien chaudière", 12,
                           date_derniere=(t - timedelta(days=400)).isoformat(),
                           prestataire=FOURNISSEURS["plombier"][0], cout_estime=E(185))
    ajouter_entretien_bien("ATL-B1", "Vérification électrique", 12,
                           date_derniere=(t - timedelta(days=200)).isoformat(),
                           prestataire=FOURNISSEURS["electricien"][0], cout_estime=E(240))
    c = _conn(ctx.base)
    c.execute(
        """INSERT INTO sinistres (id_sinistre, id_bien, date_sinistre, nature, description,
           assureur, num_declaration, montant_estime, montant_indemnise, statut,
           date_declaration, date_cloture, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("SIN-DEMO-01", "ORM-A2", "2026-02-12", "Dégât des eaux",
         "Fuite sur canalisation commune, plafond de la salle de bains endommagé",
         FOURNISSEURS["assureur"][0], "DEC-2026-00417", E(1850), E(1500), "En cours",
         "2026-02-13", "", "Sinistre fictif"))
    for i, (nom, metier) in enumerate([(FOURNISSEURS["plombier"][0], "Plombier"),
                                       (FOURNISSEURS["electricien"][0], "Électricien"),
                                       ("Peintures Delmas Fictives", "Peintre")], start=1):
        c.execute("INSERT INTO artisans (id_artisan, nom, metier, telephone, email, adresse, "
                  "note_perso, nb_interventions, derniere_intervention, notes, archive) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,0)",
                  (f"ART-DEMO-{i}", nom, metier, "04 00 00 11 0%d" % i, f"artisan{i}@exemple.test",
                   "Adresse fictive", 4, 3, "2026-02-14", "Artisan fictif"))

    docs = [
        ("DOC-DEMO-DPE-1", "VAR-M1", t - timedelta(days=3650 - 45), t + timedelta(days=45)),
        ("DOC-DEMO-DPE-2", "ORM-A1", t - timedelta(days=900), t + timedelta(days=3650 - 900)),
        ("DOC-DEMO-DPE-3", "ORM-A3", t - timedelta(days=600), t + timedelta(days=3650 - 600)),
    ]
    for id_doc, bien, emis, exp in docs:
        c.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite, type_document,
               nom_fichier, date_emission, date_expiration, statut, notes, nom_affiche, archive)
               VALUES (?,?,?,?,?,?,?,?,?,?,0)""",
            (id_doc, "bien", bien, "diagnostic_dpe", f"DPE_{bien}_fictif.pdf", emis.isoformat(),
             exp.isoformat(), "Valide", "Document fictif (aucun fichier)", f"DPE {bien}"))
        c.execute("INSERT INTO document_biens (id_document, id_bien, type_lien) VALUES (?,?,?)",
                  (id_doc, bien, "direct"))
    c.commit()
    c.close()

DOSSIER_SAUVEGARDES_DEMO = RACINE / "Sauvegardes_demo"

def _fixer_destination_sauvegardes():
    """Documentation retirée de la version publique."""
    from db.backup import definir_destination_backup  # noqa: PLC0415
    resultat = definir_destination_backup(str(DOSSIER_SAUVEGARDES_DEMO))
    if not resultat.get("ok"):
        raise RuntimeError(
            "Destination des sauvegardes de la demo impossible : " + str(resultat.get("erreur")))

def generer(chemin, aujourdhui=None, remplacer=False, journal=print):
    """Documentation retirée de la version publique."""
    cible = verifier_chemin_cible(chemin, remplacer=remplacer)
    today = aujourdhui or date.today()
    if cible.exists():
        cible.unlink()
        for ext in ("-wal", "-shm", "-journal"):
            p = Path(str(cible) + ext)
            if p.exists():
                p.unlink()
    cible.parent.mkdir(parents=True, exist_ok=True)
    database, core = _charger_application()
    ancien_core, ancien_facade = core.DB_PATH, database.DB_PATH
    core.DB_PATH = str(cible)
    database.DB_PATH = str(cible)
    ctx = _Ctx(str(cible), today)
    try:
        with _uuid_deterministe(ctx.rng):
            journal("Initialisation du schema...")
            database.init_db()
            _semer_indices(ctx)
            gest_id = _creer_gestionnaire(ctx)
            _creer_entites_et_biens(ctx, gest_id)
            journal("Fournisseurs, syndics, contrats...")
            _creer_acteurs_et_contrats(ctx)
            _creer_locataires(ctx)
            _creer_baux_et_occupation(ctx)
            journal("Loyers, paiements, revisions (2025 -> mois courant)...")
            _construire_loyers(ctx)
            journal("Depenses, travaux, amortissements, charges...")
            _creer_depenses_et_travaux(ctx)
            _creer_amortissements(ctx)
            _creer_regularisations(ctx)
            _creer_gestion_deleguee(ctx, gest_id)
            _creer_sorties(ctx)
            _creer_banque_a_rapprocher(ctx)
            _creer_vie_courante(ctx)
            from db.operations import set_parametre  # noqa: PLC0415
            set_parametre("jeu_demo_genere_le", today.isoformat())
            _fixer_destination_sauvegardes()
    finally:
        core.DB_PATH, database.DB_PATH = ancien_core, ancien_facade
    return volumes(str(cible))

def volumes(chemin):
    c = sqlite3.connect(chemin)
    out = {}
    requetes = {
        "entites": "SELECT COUNT(*) FROM societes",
        "associes": "SELECT COUNT(*) FROM associes",
        "biens": "SELECT COUNT(*) FROM biens",
        "locataires": "SELECT COUNT(*) FROM locataires",
        "locataires_actifs": "SELECT COUNT(*) FROM locataires WHERE statut_locataire='Actif'",
        "locataires_sortis": "SELECT COUNT(*) FROM locataires WHERE statut_locataire='Sorti'",
        "baux": "SELECT COUNT(*) FROM baux",
        "flux": "SELECT COUNT(*) FROM flux_financiers",
        "paiements": "SELECT COUNT(*) FROM flux_paiements_details",
        "impayes": "SELECT COUNT(*) FROM flux_financiers WHERE statut_paiement IN "
                   "('En attente','Impayé','Partiel') AND mois_facturation < strftime('%Y-%m','now')",
        "trop_percus": "SELECT COUNT(*) FROM flux_financiers WHERE statut_paiement='Trop-perçu'",
        "revisions": "SELECT COUNT(*) FROM historique_revisions",
        "regularisations": "SELECT COUNT(*) FROM regularisations_charges",
        "depenses": "SELECT COUNT(*) FROM depenses",
        "fournisseurs": "SELECT COUNT(*) FROM fournisseurs",
        "contrats": "SELECT COUNT(*) FROM contrats_fournisseurs",
        "travaux": "SELECT COUNT(*) FROM travaux",
        "amortissements": "SELECT COUNT(*) FROM amortissements",
        "releve_bancaire": "SELECT COUNT(*) FROM releve_bancaire",
        "rapproches": "SELECT COUNT(*) FROM releve_bancaire WHERE statut LIKE 'Rapproch%'",
    }
    for cle, sql in requetes.items():
        out[cle] = c.execute(sql).fetchone()[0]
    c.close()
    return out

def installer_dans_application_demo(base):
    """Documentation retirée de la version publique."""
    marqueur = RACINE / "EST_UN_DOSSIER_DEMO.txt"
    if not marqueur.exists():
        raise RefusCheminReel("Refus : pas de marqueur EST_UN_DOSSIER_DEMO.txt, ce n'est pas un dossier DEMO.")
    if _dans_un_depot_git(APP_DIR) or "(valide)" in str(RACINE).lower():
        raise RefusCheminReel("Refus : ce dossier ressemble au logiciel reel, installation de la base annulee.")
    destination = APP_DIR / "données"
    destination.mkdir(parents=True, exist_ok=True)
    cible = destination / "gestion.db"
    shutil.copy2(str(base), str(cible))
    return cible

def main(argv=None):
    p = argparse.ArgumentParser(description="Genere une base de demonstration FICTIVE.")
    p.add_argument("chemin", help="Chemin de la base a creer (hors depot, hors base reelle).")
    p.add_argument("--remplacer", action="store_true",
                   help="Ecrase un fichier existant (hors depot uniquement).")
    p.add_argument("--date", help="Date de reference AAAA-MM-JJ (defaut : aujourd'hui).")
    p.add_argument("--installer-demo", action="store_true",
                   help="Copie ensuite la base dans l'application du dossier DEMO (lanceur).")
    args = p.parse_args(argv)
    try:
        ref = date.fromisoformat(args.date) if args.date else None
        vol = generer(args.chemin, aujourdhui=ref, remplacer=args.remplacer)
        if args.installer_demo:
            installee = installer_dans_application_demo(args.chemin)
            print(f"Base installee dans {installee}")
    except RefusCheminReel as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print("Jeu de demonstration genere :")
    for k, v in vol.items():
        print(f"  {k:20s} {v}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
