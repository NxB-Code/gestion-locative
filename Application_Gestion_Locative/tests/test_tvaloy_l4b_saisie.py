"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from pathlib import Path

from db.tva_saisie import MSG_TVA_CHARGES_BAIL_CHANGE
from db.loyers import generer_flux_mensuels

SOC = 'SOC_L4B'
MOIS = '2026-01'

def _semer(db, suffixe='', *, nature='ht', taxe=True, regularisees='oui', impots=3000, charges=8000, loyer=100000):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, assujetti_tva, archive) "
              "VALUES (?, 'SCI Fictive L4b', 'IS', 'SCI', 1, 0)", (SOC,))
    bien, loc = f'bien_l4b{suffixe}', f'loc_l4b{suffixe}'
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, numero_lot, taux_tva, "
              "archive) VALUES (?, ?, ?, 40.0, 'Local commercial', 'Commercial 3-6-9', ?, ?, 0)",
              (bien, SOC, f'1 rue Fictive {suffixe}, Ville', suffixe or '1', 10 if taxe else 0))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
              "loyer_hc_bail, charges_bail, solde_ouverture, type_charges, provisions_regularisees, impots_refactures) "
              "VALUES (?, ?, ?, '2025-01-01', 'Actif', ?, ?, 0, 'Provision', ?, ?)",
              (loc, f'P.G. {suffixe or "A"}', bien, loyer, charges, regularisees, impots))
    c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
              (f'tva_nature_loyer:{bien}', nature if taxe else 'non_soumis', SOC))
    c.commit()
    c.close()
    return loc

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    try:
        return c.execute(requete, params).fetchall()
    finally:
        c.close()

def _triplet(db, loc, mois=MOIS):
    """Documentation retirée de la version publique."""
    lignes = _sql(db, "SELECT taux_tva_pdm, tva_appelee, tva_base_ht FROM flux_financiers WHERE id_locataire = ? AND mois_facturation = ?",
                  (loc, mois))
    assert len(lignes) == 1, f"{loc} {mois} : {len(lignes)} échéance(s) en base, attendu 1"
    return lignes[0]

def _ligne(db, id_transaction):
    return _sql(db, "SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))

def _texte(brut):
    brut = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', brut, flags=re.S)
    return re.sub(r'[\s  ]+', ' ', html_lib.unescape(re.sub(r'<[^>]+>', ' ', brut)))

def _formulaire(id_transaction, loc, loyer, charges, mois=MOIS, notes=''):
    return {'id_transaction': id_transaction, 'mois_facturation': mois, 'id_locataire': loc, 'loyer_hc_appele': loyer,
            'charges_appelees': charges, 'total_encaisse_reel': '0', 'date_encaissement': '', 'type_document': 'Quittance',
            'notes_paiement': notes}

def _ajouter(app, loc, loyer='1000.00', charges='80.00'):
    id_t = f'Q-{MOIS}-{loc}'
    reponse = app.post('/flux/ajouter', data=_formulaire(id_t, loc, loyer, charges))
    assert reponse.status_code in (200, 302), f"saisie : statut {reponse.status_code}"
    return id_t

def _modifier(app, id_t, loc, loyer='1000.00', charges='80.00', notes=''):
    return app.post(f'/flux/{id_t}/modifier', data=_formulaire(id_t, loc, loyer, charges, notes=notes))

def test_s1_saisie_bien_taxe_bail_renseigne(db_test, app_test):
    loc = _semer(db_test)
    _ajouter(app_test, loc)
    assert _triplet(db_test, loc) == (1000, 10300, 103000)

def test_s2_saisie_bien_non_soumis(db_test, app_test):
    loc = _semer(db_test, taxe=False)
    _ajouter(app_test, loc)
    assert _triplet(db_test, loc) == (0, 0, None)

def test_s3_saisie_bail_a_renseigner(db_test, app_test):
    loc = _semer(db_test, regularisees=None, impots=None)
    _ajouter(app_test, loc)
    assert _triplet(db_test, loc) == (None, 0, None)

def test_m1_loyer_modifie_refait_la_tva_part_des_charges_gardee(db_test, app_test):
    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (1000, 10300, 103000)
    _modifier(app_test, f'Q-{MOIS}-{loc}', loc, loyer='1200.00')
    assert _triplet(db_test, loc) == (1000, 12300, 123000)

def test_m2_loyer_inchange_triplet_inchange_a_l_octet(db_test, app_test):
    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    avant = _triplet(db_test, loc)
    _modifier(app_test, f'Q-{MOIS}-{loc}', loc, notes='note neuve')
    assert _triplet(db_test, loc) == avant
    assert _sql(db_test, "SELECT notes_paiement FROM flux_financiers WHERE id_locataire = ?", (loc,))[0][0].endswith('note neuve')

def test_m3_tva_comprise(db_test, app_test):
    loc = _semer(db_test, nature='ttc', charges=0, regularisees=None, impots=None)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (1000, 0, None)
    _modifier(app_test, f'Q-{MOIS}-{loc}', loc, loyer='1200.00', charges='0.00')
    assert _triplet(db_test, loc) == (1000, 0, None)

def test_m4_m5_changement_de_bien_refait_la_tva_et_journalise(db_test, app_test):
    a = _semer(db_test)
    generer_flux_mensuels(MOIS)
    b = _semer(db_test, 'b', taxe=False)
    id_t = f'Q-{MOIS}-{a}'
    _modifier(app_test, id_t, b)
    assert _sql(db_test, "SELECT id_locataire FROM flux_financiers WHERE id_transaction = ?", (id_t,)) == [(b,)]
    assert _triplet(db_test, b) == (0, 0, None)
    lignes = _sql(db_test, "SELECT description, detail_avant, detail_apres FROM journal_audit WHERE description LIKE 'TVA refaite%'")
    assert len(lignes) == 1, lignes
    assert "autre bien" in lignes[0][0] and lignes[0][1] and lignes[0][2] and lignes[0][1] != lignes[0][2]
    _modifier(app_test, id_t, a)
    assert _triplet(db_test, a) == (1000, 10300, 103000)

def test_r1_loyer_revise_tva_refaite(db_test, app_test):

    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (1000, 10300, 103000)
    c = sqlite3.connect(db_test)
    c.execute("UPDATE locataires SET loyer_hc_indexe = ? WHERE id_locataire = ?", (110000, loc))
    c.commit()
    c.close()
    generer_flux_mensuels('2026-02')
    assert _triplet(db_test, loc, '2026-02') == (1000, 11300, 113000)
    _modifier(app_test, f'Q-{MOIS}-{loc}', loc, loyer='1100.00')
    assert _triplet(db_test, loc) == (1000, 11300, 113000)
    texte = _texte(app_test.get(f'/avis/{loc}?mois={MOIS}').get_data(as_text=True))
    assert '113,00 €' in texte and '1 293,00 €' in texte, f"TVA ou total du loyer révisé absents ; lu : {texte[:700]}"

def test_d1_charges_modifiees_bail_non_part_recalculee(db_test, app_test):
    loc = _semer(db_test, regularisees='non', impots=None)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (1000, 10800, 108000)
    _modifier(app_test, f'Q-{MOIS}-{loc}', loc, charges='120.00')
    assert _triplet(db_test, loc) == (1000, 11200, 112000)

def test_d2_charges_modifiees_bail_oui_part_gardee(db_test, app_test):
    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    _modifier(app_test, f'Q-{MOIS}-{loc}', loc, charges='90.00')
    assert _triplet(db_test, loc) == (1000, 10300, 103000)

def _changer_bail(db, loc, regularisees):
    c = sqlite3.connect(db)
    c.execute("UPDATE locataires SET provisions_regularisees = ? WHERE id_locataire = ?", (regularisees, loc))
    c.commit()
    c.close()

def test_d3_garde_bail_change_refus_ferme(db_test, app_test):
    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    id_t = f'Q-{MOIS}-{loc}'
    _changer_bail(db_test, loc, 'non')
    avant = _ligne(db_test, id_t)
    reponse = _modifier(app_test, id_t, loc, charges='90.00')
    assert MSG_TVA_CHARGES_BAIL_CHANGE in _texte(reponse.get_data(as_text=True)), "texte du refus absent de la page"
    assert MSG_TVA_CHARGES_BAIL_CHANGE == ("Charges non modifiées : le réglage du bail sur la TVA des charges a changé depuis la "
                                           "création de cette échéance. Remettez les charges d'origine, ou recalculez la TVA de "
                                           "l'échéance (« Recalculer la TVA de cette échéance », sur l'avis du mois).")
    assert _ligne(db_test, id_t) == avant, "le refus a écrit quelque chose"

def test_d3_temoin_loyer_seul_accepte_part_figee_gardee(db_test, app_test):
    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    _changer_bail(db_test, loc, 'non')
    _modifier(app_test, f'Q-{MOIS}-{loc}', loc, loyer='1200.00')
    assert _triplet(db_test, loc) == (1000, 12300, 123000)

def test_d4_bail_devenu_a_renseigner_refus(db_test, app_test):
    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    id_t = f'Q-{MOIS}-{loc}'
    _changer_bail(db_test, loc, None)
    avant = _ligne(db_test, id_t)
    reponse = _modifier(app_test, id_t, loc, charges='90.00')
    assert MSG_TVA_CHARGES_BAIL_CHANGE in _texte(reponse.get_data(as_text=True))
    assert _ligne(db_test, id_t) == avant

def test_e1_reglage_illisible_echeance_creee_non_calculee_avis_bloque(db_test, app_test, monkeypatch):
    import db.fiscal.tva_echeance as te
    reel = te.figement_tva
    loc = _semer(db_test)

    def piege(*args, **kwargs):
        raise ValueError("réglage du bail illisible (simulé)")
    monkeypatch.setattr(te, 'figement_tva', piege)
    _ajouter(app_test, loc)
    monkeypatch.setattr(te, 'figement_tva', reel)
    assert _triplet(db_test, loc) == (None, 0, None)
    texte = _texte(app_test.get(f'/avis/{loc}?mois={MOIS}').get_data(as_text=True))
    assert "Avis bloqué" in texte, f"texte de blocage absent ; lu : {texte[:400]}"

def test_j1_fige_illisible_remis_a_non_calcule_trace_au_journal(db_test, app_test):
    from db.tva_saisie import JOURNAL_NON_CALCULEE
    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    id_t = f'Q-{MOIS}-{loc}'
    c = sqlite3.connect(db_test)
    c.execute("UPDATE flux_financiers SET tva_base_ht = 200000 WHERE id_transaction = ?", (id_t,))
    c.commit()
    c.close()
    _modifier(app_test, id_t, loc, loyer='1200.00')
    assert _triplet(db_test, loc) == (None, 0, None)
    lignes = _sql(db_test, "SELECT entite_id, description, detail_avant FROM journal_audit WHERE description = ?", (JOURNAL_NON_CALCULEE,))
    assert lignes == [(id_t, JOURNAL_NON_CALCULEE, "brut (1000, 10300, 200000)")], lignes

def test_j1_temoin_fige_lisible_aucune_ligne_au_journal(db_test, app_test):
    from db.tva_saisie import JOURNAL_NON_CALCULEE
    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    _modifier(app_test, f'Q-{MOIS}-{loc}', loc, loyer='1200.00')
    assert _triplet(db_test, loc) == (1000, 12300, 123000)
    assert _sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE description = ?", (JOURNAL_NON_CALCULEE,)) == [(0,)]

def test_v1_la_route_flux_n_ecrit_aucune_colonne_de_tva():
    texte = (Path(__file__).resolve().parents[1] / 'routes' / 'flux.py').read_text(encoding='utf-8')
    for colonne in ('taux_tva_pdm', 'tva_appelee', 'tva_base_ht'):
        assert colonne not in texte, f"routes/flux.py nomme {colonne}"

    assert len(texte.splitlines()) <= 3794, f"routes/flux.py : {len(texte.splitlines())} lignes (budget 3794)"
