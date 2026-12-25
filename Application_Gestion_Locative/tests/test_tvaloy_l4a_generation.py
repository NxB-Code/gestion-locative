"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from db.loyers import RefusAbandonCreance, abandonner_reste_flux, ajouter_paiement_detail, generer_flux_mensuels

SOC = 'SOC_L4A'
MOIS = '2026-01'

def _semer(db, suffixe='', *, nature='ht', taxe=True, forfait=False, regularisees=None, impots=None, charges=8000, loyer=100000,
           entree='2025-01-01'):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, assujetti_tva, archive) "
              "VALUES (?, 'SCI Fictive L4a', 'IS', 'SCI', 1, 0)", (SOC,))
    bien, loc = f'bien_l4a{suffixe}', f'loc_l4a{suffixe}'
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, numero_lot, taux_tva, "
              "archive) VALUES (?, ?, ?, 40.0, 'Local commercial', 'Commercial 3-6-9', ?, ?, 0)",
              (bien, SOC, f'1 rue Fictive {suffixe}, Ville', suffixe or '1', 10 if taxe else 0))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
              "loyer_hc_bail, charges_bail, solde_ouverture, type_charges, provisions_regularisees, impots_refactures) "
              "VALUES (?, ?, ?, ?, 'Actif', ?, ?, 0, ?, ?, ?)",
              (loc, f'P.G. {suffixe or "A"}', bien, entree, loyer, charges, 'Forfait' if forfait else 'Provision', regularisees, impots))
    if taxe:
        c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
                  (f'tva_nature_loyer:{bien}', nature, SOC))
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

def _texte(brut):
    """Documentation retirée de la version publique."""
    brut = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', brut, flags=re.S)
    return re.sub(r'[\s  ]+', ' ', html_lib.unescape(re.sub(r'<[^>]+>', ' ', brut)))

def test_g1_loyer_seul(db_test):

    loc = _semer(db_test, charges=0)
    assert generer_flux_mensuels(MOIS)[0] == 1
    assert _triplet(db_test, loc) == (1000, 10000, 100000)

def test_g2_loyer_et_forfait(db_test):

    loc = _semer(db_test, forfait=True)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (1000, 10800, 108000)

def test_g3_provisions_non_regularisees(db_test):

    loc = _semer(db_test, regularisees='non')
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (1000, 10800, 108000)

def test_g4_provisions_regularisees_et_impots(db_test):

    loc = _semer(db_test, regularisees='oui', impots=3000)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (1000, 10300, 103000)

def test_g5_bien_sans_taux_a_renseigner(db_test):

    loc = _semer(db_test, taxe=False, regularisees='oui', impots=3000)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (None, 0, None)

def test_g5b_bien_declare_non_soumis(db_test):

    loc = _semer(db_test, taxe=False, regularisees='oui', impots=3000)
    c = sqlite3.connect(db_test)
    c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('tva_nature_loyer:bien_l4a', 'non_soumis', ?)", (SOC,))
    c.commit()
    c.close()
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (0, 0, None)

def test_g6_bien_taxe_bail_a_renseigner(db_test):

    loc = _semer(db_test)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (None, 0, None)

def test_g7_bien_tva_comprise_base_nulle(db_test):

    loc = _semer(db_test, nature='ttc', charges=0)
    generer_flux_mensuels(MOIS)
    assert _triplet(db_test, loc) == (1000, 0, None)

def test_g8_prorata_d_entree(db_test):

    loc = _semer(db_test, entree='2026-01-16', regularisees='non')
    generer_flux_mensuels(MOIS)
    l, c = _sql(db_test, "SELECT loyer_hc_appele, charges_appelees FROM flux_financiers WHERE id_locataire = ?", (loc,))[0]
    assert 0 < l < 100000 and 0 < c < 8000, f"prorata non appliqué : loyer {l}, charges {c}"
    base = l + c
    assert _triplet(db_test, loc) == (1000, (base * 1000 + 5000) // 10000, base)

def test_g9_contexte_lu_une_fois_par_societe(db_test, monkeypatch):
    import db.fiscal.tva_echeance as te
    reel = te.contextes_tva_societe
    appels = []

    def compteur(conn, id_societe):
        appels.append(id_societe)
        return reel(conn, id_societe)
    monkeypatch.setattr(te, 'contextes_tva_societe', compteur)
    a = _semer(db_test, 'a', regularisees='oui', impots=3000)
    b = _semer(db_test, 'b', regularisees='oui', impots=3000)
    assert generer_flux_mensuels(MOIS)[0] == 2
    assert appels == [SOC], f"contextes_tva_societe appelé {len(appels)} fois : {appels}, attendu 1 fois pour {SOC}"
    assert _triplet(db_test, a) == _triplet(db_test, b) == (1000, 10300, 103000)

def test_g10_reglage_illisible_echeance_non_calculee_et_avis_refuse(db_test, app_test):
    mauvais = _semer(db_test, 'a', regularisees='peut-être')
    bon = _semer(db_test, 'b', regularisees='oui', impots=3000)
    crees = generer_flux_mensuels(MOIS)[0]
    assert crees == 2, f"{crees} échéance(s) créée(s), attendu 2 : l'échéance au réglage illisible ne perd pas le mois des autres"
    assert _triplet(db_test, mauvais) == (None, 0, None)
    assert _triplet(db_test, bon) == (1000, 10300, 103000)
    reponse = app_test.get(f'/avis/{mauvais}?mois={MOIS}')
    texte = _texte(reponse.get_data(as_text=True))
    assert reponse.status_code == 200, f"aperçu de l'avis : statut {reponse.status_code}"
    assert 'Document non établi' in texte and 'bail' in texte, f"texte de refus absent ; lu : {texte[:400]}"
    assert 'TVA 10 %' not in texte and '103,00' not in texte, f"un montant de TVA est rendu malgré le refus ; lu : {texte[:400]}"

def test_g10b_erreur_du_calcul_echeance_non_calculee_les_autres_generees(db_test, app_test, monkeypatch):

    import db.fiscal.tva_echeance as te
    reel = te.figement_tva
    mauvais = _semer(db_test, 'a', regularisees='oui', impots=3000)
    bon = _semer(db_test, 'b', regularisees='oui', impots=3000)

    def piege(loyer, charges, contexte, **bail):
        if contexte is not None and charges == 8000 and loyer == 100000 and piege.premier:
            piege.premier = False
            raise ValueError("réglage du bail illisible (simulé)")
        return reel(loyer, charges, contexte, **bail)
    piege.premier = True
    monkeypatch.setattr(te, 'figement_tva', piege)
    assert generer_flux_mensuels(MOIS)[0] == 2, "une erreur de calcul ne fait perdre le mois d'aucun autre locataire"
    triplets = {loc: _triplet(db_test, loc) for loc in (mauvais, bon)}
    assert sorted(triplets.values(), key=repr) == sorted([(None, 0, None), (1000, 10300, 103000)], key=repr), triplets
    non_calcule = next(loc for loc, t in triplets.items() if t == (None, 0, None))
    monkeypatch.setattr(te, 'figement_tva', reel)
    texte = _texte(app_test.get(f'/avis/{non_calcule}?mois={MOIS}').get_data(as_text=True))
    assert '103,00' not in texte and 'TVA 10 %' not in texte, f"un montant de TVA est rendu pour une échéance non calculée ; lu : {texte[:400]}"

    assert ("Avis bloqué : cette échéance a été créée sans calcul de TVA, alors que le bien" in texte
            and "Calculer la TVA de cette échéance" in texte), f"texte de blocage absent ; lu : {texte[:400]}"

def test_g11_bail_commercial_une_echeance_par_mois(db_test):
    loc = _semer(db_test, regularisees='oui', impots=3000)
    for mois in ('2026-01', '2026-02', '2026-03'):
        assert generer_flux_mensuels(mois)[0] == 1
    assert generer_flux_mensuels('2026-01')[0] == 0
    mois = [r[0] for r in _sql(db_test, "SELECT mois_facturation FROM flux_financiers WHERE id_locataire = ? ORDER BY mois_facturation",
                               (loc,))]
    assert mois == ['2026-01', '2026-02', '2026-03'], f"échéances lues : {mois}"

def test_g12_remise_refusee_sur_l_echeance_generee(db_test):
    loc = _semer(db_test, regularisees='oui', impots=3000)
    generer_flux_mensuels(MOIS)
    avant = _triplet(db_test, loc)
    assert avant == (1000, 10300, 103000)
    transaction = f'Q-{MOIS}-{loc}'
    total = _sql(db_test, "SELECT total_appele FROM flux_financiers WHERE id_transaction = ?", (transaction,))[0][0]
    ajouter_paiement_detail(transaction, f'{MOIS}-15', total - 50, 'Virement', 'REF-L4A', '', autoriser_trop_percu=True,
                            autoriser_date_future=True)
    with pytest.raises(RefusAbandonCreance) as refus:
        abandonner_reste_flux(transaction)
    assert 'tva' in str(refus.value).lower(), f"refus pour un autre motif que la TVA : {refus.value}"
    assert _sql(db_test, "SELECT COALESCE(remise_base, 0), COALESCE(remise_taxe, 0) FROM flux_financiers WHERE id_transaction = ?",
                (transaction,)) == [(0, 0)]
    assert _triplet(db_test, loc) == avant

def test_p6a_avis_mensuel_total_juste(db_test, app_test, monkeypatch):
    loc = _semer(db_test, regularisees='oui', impots=3000)
    generer_flux_mensuels(MOIS)
    reponse = app_test.get(f'/avis/{loc}?mois={MOIS}')
    assert reponse.status_code == 200
    texte = _texte(reponse.get_data(as_text=True))
    assert '1 133,00 €' in texte, f"Loyer TTC absent ; lu : {texte[:700]}"
    assert '1 183,00 €' in texte, f"total du mois 1 183,00 € absent ; lu : {texte[:700]}"
    assert '1 213,00 €' not in texte, f"ancien total (charges de la base comptées deux fois) rendu ; lu : {texte[:700]}"
    assert re.search(r'hors TVA\s*50,00 €', texte), f"provisions hors base 50,00 € absentes ; lu : {texte[:700]}"

    import pdf_service
    from flask import Response
    from routes.locatif import avis
    if not pdf_service.get_pdf_engine():
        pytest.skip('moteur PDF du logiciel absent : la route du PDF ne rend rien sans lui')
    saisi = {}

    def espion(gabarit, contexte, nom, **options):
        saisi.update(contexte)
        return Response(b'%PDF', mimetype='application/pdf')
    monkeypatch.setattr(avis, 'generer_pdf_depuis_template', espion)
    assert app_test.get(f'/avis/{loc}/pdf?mois={MOIS}').status_code == 200
    assert saisi['total_brut'] == 118300 and saisi['charges'] == 5000 and saisi['cases']['total'] == 118300, (
        f"PDF : total_brut {saisi.get('total_brut')}, charges {saisi.get('charges')}, cases {saisi.get('cases')}")

def test_p6b_avis_trimestriel_somme_des_trois_totaux(db_test, app_test):
    loc = _semer(db_test, regularisees='oui', impots=3000)
    for mois in ('2026-01', '2026-02', '2026-03'):
        generer_flux_mensuels(mois)
    reponse = app_test.get(f'/avis/{loc}/trimestre?annee=2026&trimestre=1')
    assert reponse.status_code == 200
    texte = _texte(reponse.get_data(as_text=True))

    assert '3 549,00 €' in texte, f"total du trimestre 3 549,00 € absent ; lu : {texte[:900]}"
    assert '3 639,00 €' not in texte, f"ancien total du trimestre rendu ; lu : {texte[:900]}"
    assert re.search(r'50,00 € × 3 150,00 €', texte), f"ligne des provisions hors base (50,00 € × 3 = 150,00 €) absente ; lu : {texte[:900]}"

def _ligne(taux, tva, base, loyer=100000, charges=8000):
    return {'taux_tva_pdm': taux, 'tva_appelee': tva, 'tva_base_ht': base, 'loyer_hc_appele': loyer, 'charges_appelees': charges,
            'remise_base': 0, 'remise_taxe': 0}

def _contexte_ht():
    from db.fiscal.tva_echeance import ContexteTVA, ETAT_TAXE, NATURE_HT, TAXE
    return ContexteTVA(etat=ETAT_TAXE, motif=None, nature=NATURE_HT, taux_pdm=1000, carte='IS', statut=TAXE)

def test_a_figer_garde_la_part_des_charges_figee():
    from db.fiscal.tva_echeance import tva_a_figer

    assert tva_a_figer(_ligne(1000, 10300, 103000), 120000, _contexte_ht()) == (1000, 12300, 123000)

def test_a_figer_base_nulle_est_le_loyer():
    from db.fiscal.tva_echeance import tva_a_figer

    assert tva_a_figer(_ligne(1000, 10000, None), 50004, _contexte_ht()) == (1000, 5000, 50004)

def test_a_figer_tva_nulle_base_none():
    from db.fiscal.tva_echeance import tva_a_figer

    assert tva_a_figer(_ligne(1000, 10000, None), 4, _contexte_ht()) == (1000, 0, None)

def test_a_figer_tva_comprise_et_non_taxe_inchanges():
    from db.fiscal.tva_echeance import tva_a_figer

    assert tva_a_figer(_ligne(1000, 0, None, loyer=11000, charges=0), 22000, _contexte_ht()) == (1000, 0, None)

    assert tva_a_figer(_ligne(0, 0, None), 120000, _contexte_ht()) == (0, 0, None)
    assert tva_a_figer(_ligne(None, 0, None), 120000, _contexte_ht()) == (None, 0, None)

def test_a_figer_forcer_est_le_triplet_de_figement():
    from db.fiscal.tva_echeance import tva_a_figer

    bail = {'forfait': 0, 'regularisees': 'oui', 'impots': 3000}
    assert tva_a_figer(None, 100000, _contexte_ht(), True, charges=8000, bail=bail) == (1000, 10300, 103000)

def test_figee_pour_loyer_garde_la_part_des_charges_figee():
    from db.fiscal.tva_echeance import tva_figee_pour_loyer

    assert tva_figee_pour_loyer(_ligne(1000, 10300, 103000), 120000) == 12300

    assert tva_figee_pour_loyer(_ligne(1000, 10000, None), 50004) == 5000

    assert tva_figee_pour_loyer(_ligne(1000, 0, None, loyer=11000, charges=0), 22000) == 0
