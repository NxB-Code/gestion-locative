"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

AUJOURDHUI = date.today()
ANNEE = AUJOURDHUI.year if AUJOURDHUI.month > 5 else AUJOURDHUI.year - 1
M1, M2, M3, M_ARCHIVE = (f'{ANNEE}-{mois:02d}' for mois in (2, 3, 4, 5))
APPEL = 64631
SOC, BIEN, LOC = 'SOC-B', 'BIEN-B', 'LOC-B'

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _locataire(db):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI Fictive B', 0)", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive, gestion_deleguee) "
             "VALUES (?, ?, '1 rue Fictive', 40, 0, 0)", (BIEN, SOC))
    _sql(db, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire, date_entree_bail, "
             "date_expiration_bail, loyer_hc_bail, loyer_hc_indexe, charges_bail, charges_actuelles, solde_ouverture, "
             "archive) VALUES (?, ?, 'Locataire Fictif', 'Actif', '2025-01-01', '2030-12-31', 60000, 60000, 4631, 4631, 0, 0)",
         (LOC, BIEN))

def _flux(db, ident, mois, total, encaisse, statut, loyer=60000, charges=4631, archive=0):
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
             "total_appele, total_encaisse_reel, date_encaissement, solde_comptable, statut_paiement, archive, rapproche, "
             "report_mois_precedent) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
         (ident, mois, LOC, loyer, charges, total, encaisse, f'{mois}-05' if encaisse else '', total - encaisse, statut,
          archive, total - (loyer or 0) - (charges or 0)))

def _s_inv(db):
    _locataire(db)
    _flux(db, 'F1', M1, APPEL, 30000, 'Partiel')
    _flux(db, 'F2', M2, 99262, 150000, 'Trop-perçu')
    _flux(db, 'F3', M3, 13893, 0, 'Impayé')

def _s_rep(db):
    _locataire(db)
    _flux(db, 'F1', M1, APPEL, 0, 'Impayé')
    _flux(db, 'F2', M2, 129262, 0, 'Impayé')

def _ligne(db, ident):
    return dict(_sql(db, "SELECT * FROM flux_financiers WHERE id_transaction = ?", (ident,))[0])

@pytest.mark.parametrize('loyer, charges, tva, remise, attendu', [
    (60000, 4631, 0, 0, APPEL),
    (0, 0, 0, 0, 0),
    (60000, 4631, 12926, 50, APPEL + 12926 - 50),
    (None, None, 0, 0, 129262),
], ids=['cumul', 'franchise', 'tva_et_remise', 'ancienne'])
def test_b1_moteur_attend_et_compare_l_appel_du_mois(app_test, db_test, loyer, charges, tva, remise, attendu):
    from services.rapprochement_engine import _extraire_montant_centimes, _extraire_montant_origine
    _s_rep(db_test)
    _sql(db_test, "UPDATE flux_financiers SET loyer_hc_appele = ?, charges_appelees = ?, taux_tva_pdm = ?, tva_appelee = ?, "
                  "remise_base = ?, date_remise = ? WHERE id_transaction = 'F2'",
         (loyer, charges, 2000 if tva else None, tva, remise, f'{M2}-06' if remise else None))
    ligne = _ligne(db_test, 'F2')
    assert _extraire_montant_origine(ligne, 'flux_loyer_attendu') == attendu
    assert _extraire_montant_centimes(ligne, 'flux_financier') == attendu

def _carte(app, ident):
    """Documentation retirée de la version publique."""
    page = app.get(f'/rapprochement/flux_loyer_attendu/{ident}').get_data(as_text=True)
    soupe = BeautifulSoup(page, 'html.parser')
    cases = (soupe.find(attrs={'data-testid': f'operation-{cle}'}) for cle in ('attendu', 'encaisse', 'reste'))
    return [None if case is None else ''.join(case.get_text().split()) for case in cases]

@pytest.mark.parametrize('semis, ident, attendu', [
    (_s_rep, 'F2', ['646,31€', '0,00€', '646,31€']),
    (_s_inv, 'F1', ['646,31€', '646,31€', '0,00€']),
    (_s_inv, 'F3', ['646,31€', '507,38€', '138,93€']),
], ids=['cumul', 'paye_plus_tard', 'partiel'])
def test_b1_carte_lit_la_ventilation(app_test, db_test, semis, ident, attendu):
    semis(db_test)
    assert _carte(app_test, ident) == attendu

@pytest.mark.parametrize('cas', ['archive', 'avant_reprise', 'locataire_inconnu'])
def test_b1_carte_d_un_flux_hors_du_compte_sans_reste_a_encaisser(app_test, db_test, cas):
    """Documentation retirée de la version publique."""
    _s_inv(db_test)
    _flux(db_test, 'F9', M_ARCHIVE, APPEL, 20000, 'Partiel', archive=int(cas == 'archive'))
    if cas == 'avant_reprise':
        _sql(db_test, "UPDATE locataires SET mois_reprise = ? WHERE id_locataire = ?", (f'{ANNEE + 1}-01', LOC))
    elif cas == 'locataire_inconnu':
        _sql(db_test, "UPDATE flux_financiers SET id_locataire = 'LOC-INCONNU' WHERE id_transaction = 'F9'")
    for ident, montant in (('RB-LOIN', 90000), ('RB-JUSTE', APPEL), ('RB-PRES', 65000)):
        _sql(db_test, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, id_societe) VALUES (?, ?, ?, ?, ?)",
             (ident, f'{M_ARCHIVE}-06', f'VIREMENT {ident}', montant, SOC))
    assert _carte(app_test, 'F9') == ['646,31€', '200,00€', None]
    reponse = app_test.get('/rapprochement/flux_loyer_attendu/F9')
    texte = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').get_text(' ')
    assert reponse.status_code == 200 and 'Reste à encaisser' not in texte and 'None' not in texte
    rangs = [texte.find(f'VIREMENT {ident}') for ident in ('RB-JUSTE', 'RB-PRES', 'RB-LOIN')]
    if cas == 'locataire_inconnu':
        assert rangs == [-1, -1, -1]
    else:
        assert -1 not in rangs and rangs == sorted(rangs)

def _non_encaisses():
    from services.comptabilite_alertes import loyers_non_encaisses
    return sorted((x['mois_facturation'], x['montant_attendu_centimes'], x['montant_encaisse_centimes'], x['ecart_centimes'])
                  for x in loyers_non_encaisses(SOC, ANNEE))

def test_b1_a_verifier_ne_liste_que_le_mois_reste_du(app_test, db_test):
    """Documentation retirée de la version publique."""
    _s_inv(db_test)
    assert _non_encaisses() == [(M3, APPEL, 50738, 13893)]
    page = app_test.get(f'/comptabilite?onglet=a-verifier&annee={ANNEE}&id_societe={SOC}').get_data(as_text=True)
    texte = ''.join(BeautifulSoup(page, 'html.parser').get_text().split())
    assert '138,93' in texte and '992,62' not in texte

def test_b1_a_verifier_deux_mois_impayes_deux_loyers(app_test, db_test):
    _s_rep(db_test)
    assert _non_encaisses() == [(M1, APPEL, 0, APPEL), (M2, APPEL, 0, APPEL)]

def test_b1_ecart_de_montant_compare_au_loyer_du_mois(app_test, db_test):
    from services.comptabilite_alertes import ecarts_de_montant
    _s_rep(db_test)
    _sql(db_test, "INSERT INTO rapprochements (id_origine, type_origine, type_flux, id_flux, montant_centimes, statut) "
                  "VALUES ('F2', 'flux_loyer_attendu', 'releve_bancaire', 'RB-B1', ?, 'valide')", (APPEL,))
    assert ecarts_de_montant(SOC, ANNEE) == []

def _cloture(mois):
    from services.cloture_mensuelle_directe import construire_cloture_mensuelle_locatif_direct
    (ligne,) = construire_cloture_mensuelle_locatif_direct(mois, id_societe=SOC)['lignes']
    return ligne

@pytest.mark.parametrize('mois, appele, solde, code, statut, cloture', [
    (M1, APPEL, 0, 'quittance', 'Soldé', 'pret'),
    (M3, APPEL, 13893, 'recu_partiel', 'Partiel', 'a_verifier'),
], ids=['m1_paye_plus_tard', 'm3_partiel'])
def test_b1_cloture_suit_la_ventilation(app_test, db_test, mois, appele, solde, code, statut, cloture):
    _s_inv(db_test)
    ligne = _cloture(mois)
    assert (ligne['total_appele'], ligne['solde'], ligne['document_paiement']['code']) == (appele, solde, code)
    assert (ligne['statut_paiement'], ligne['statut_cloture'], ligne['arriere_anterieur']) == (statut, cloture, False)
    assert 'Loyer non encaisse' not in ligne['alertes']

def test_b1_cloture_credit_et_memes_documents_que_les_quittances(app_test, db_test):
    from db.loyers import get_quittances_unifiees
    _s_inv(db_test)
    assert _cloture(M2)['solde'] == -50738
    codes = {q['id_ref']: q['type_document_paiement'] for q in get_quittances_unifiees(id_societe=SOC)}
    for ident, mois in (('F1', M1), ('F2', M2), ('F3', M3)):
        assert _cloture(mois)['document_paiement']['code'] == codes[ident], ident

def test_b1_cloture_mois_impaye_appelle_un_loyer_et_doit_deux(app_test, db_test):
    _s_rep(db_test)
    ligne = _cloture(M2)
    assert (ligne['total_appele'], ligne['solde']) == (APPEL, 129262)
    assert 'Loyer non encaisse' in ligne['alertes']

def test_b1_cloture_franchise_apres_un_impaye_n_appelle_rien(app_test, db_test):
    _locataire(db_test)
    _flux(db_test, 'F1', M1, APPEL, 0, 'Impayé')
    _flux(db_test, 'F2', M2, APPEL, 0, 'Impayé', loyer=0, charges=0)
    ligne = _cloture(M2)
    assert (ligne['total_appele'], ligne['solde'], ligne['statut_cloture']) == (0, APPEL, 'a_verifier')
    assert ligne['arriere_anterieur'] is True and 'Loyer non encaisse' not in ligne['alertes']

@pytest.mark.parametrize('regle, solde', [(True, 0), (False, APPEL)], ids=['regle_depuis', 'toujours_du'])
def test_b1_cloture_d_un_mois_sans_loyer_suit_les_paiements_posterieurs(app_test, db_test, regle, solde):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    _flux(db_test, 'F1', M1, APPEL, 0, 'Impayé')
    _flux(db_test, 'F3', M3, 2 * APPEL, 2 * APPEL if regle else 0, 'Soldé' if regle else 'Impayé')
    ligne = _cloture(M2)
    assert (ligne['nb_flux'], ligne['solde'], ligne['statut_cloture']) == (0, solde, 'a_preparer')

@pytest.mark.parametrize('regle, solde', [(True, 0), (False, 30000)], ids=['regle_depuis', 'toujours_du'])
def test_b1_cloture_arriere_d_ouverture_regle_plus_tard(app_test, db_test, regle, solde):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    _sql(db_test, "UPDATE locataires SET solde_ouverture = 30000 WHERE id_locataire = ?", (LOC,))
    _flux(db_test, 'F3', M3, APPEL + 30000, APPEL + 30000 if regle else 0, 'Soldé' if regle else 'Impayé')
    assert _cloture(M2)['solde'] == solde

def test_tresorerie_et_cloture_disent_le_meme_statut(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.operations import get_tresorerie_previsionnelle
    _locataire(db_test)
    _flux(db_test, 'F1', M1, APPEL, 0, 'Impayé')
    _flux(db_test, 'F2', M2, 2 * APPEL, 0, 'Impayé')
    _flux(db_test, 'F3', M3, 3 * APPEL, 3 * APPEL, 'Soldé')
    _flux(db_test, 'F4', M_ARCHIVE, APPEL, 0, 'En attente')
    statuts = {m['mois']: m['statut'] for m in get_tresorerie_previsionnelle(1, 24)}
    vus = [(statuts[mois], _cloture(mois)['statut_paiement'], _cloture(mois)['solde']) for mois in (M1, M2, M3, M_ARCHIVE)]
    assert vus == [('À jour', 'Soldé', 0)] * 3 + [('Impayé', 'Impayé', APPEL)]

def _il_y_a(recul):
    """Documentation retirée de la version publique."""
    annee, mois = divmod(AUJOURDHUI.year * 12 + AUJOURDHUI.month - 1 - recul, 12)
    return f'{annee}-{mois + 1:02d}'

R1, R2, R3, R4 = (_il_y_a(recul) for recul in (4, 3, 2, 1))

def _s_inv_recent(db):
    """Documentation retirée de la version publique."""
    _locataire(db)
    _flux(db, 'F1', R1, APPEL, 30000, 'Partiel')
    _flux(db, 'F2', R2, 99262, 150000, 'Trop-perçu')
    _flux(db, 'F3', R3, 13893, 0, 'Impayé')
    _flux(db, 'F9', R4, APPEL, 20000, 'Partiel', archive=1)

def _carte_patrimoine():
    from services.cartographie_patrimoine import construire_cartographie_patrimoine
    graphe = construire_cartographie_patrimoine()
    societe = next(s for s in graphe['societes'] if s['id_societe'] == SOC)
    return graphe, societe, next(b for b in societe['biens'] if b['id_bien'] == BIEN)

def test_b2_carte_du_patrimoine_flux_vivants_et_mois_restes_dus(app_test, db_test):
    _s_inv_recent(db_test)
    graphe, societe, bien = _carte_patrimoine()
    annee = str(AUJOURDHUI.year)
    assert bien['nb_flux'] == 3
    assert societe['loyers_directs_encaisses_cents'] == sum(
        encaisse for mois, encaisse in ((R1, 30000), (R2, 150000), (R3, 0)) if mois.startswith(annee))
    assert societe['nb_impayes_annee'] == (1 if R3.startswith(annee) else 0)
    serie = dict(zip(graphe['series_a3']['mois'], graphe['series_a3']['encaissements_par_bien'][BIEN]))
    assert (serie[R1], serie[R2], serie[R3], serie[R4]) == (30000, 150000, 0, 0)

def test_b2_carte_locataire_a_jour_malgre_un_mois_suivant_archive(app_test, db_test):
    _locataire(db_test)
    _flux(db_test, 'F1', f'{AUJOURDHUI.year}-01', APPEL, APPEL, 'Soldé')
    _flux(db_test, 'F9', f'{AUJOURDHUI.year}-02', APPEL, 0, 'Impayé', archive=1)
    assert _carte_patrimoine()[2]['locataire_actif']['flux_a_jour'] is True

@pytest.mark.parametrize('societe', [None, SOC], ids=['toutes', 'une_societe'])
def test_b2_revenus_par_bien_sans_l_archive(app_test, db_test, societe):
    from db.operations import get_revenus_par_bien
    _s_inv_recent(db_test)
    _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                  "VALUES ('BIEN-VIDE', ?, '2 rue Fictive', 20, 0)", (SOC,))
    revenus = {r['id_bien']: r['total_encaisse'] for r in get_revenus_par_bien(8, societe)}
    assert (revenus[BIEN], revenus['BIEN-VIDE']) == (180000, 0)

def test_b2_rentabilite_sans_l_archive(app_test, db_test):
    from db.fiscal.rentabilite import get_rentabilite_biens
    _s_inv_recent(db_test)
    (bien,) = [r for r in get_rentabilite_biens() if r['loyers_annuels']]
    assert bien['loyers_annuels'] == 180000

def test_b2_liste_de_controle_compte_les_mois_payes(app_test, db_test):
    from services.checklist_documents import _compter_flux_directs
    _s_inv_recent(db_test)
    assert _compter_flux_directs(LOC) == {'total': 3, 'soldes': 2}
