"""Documentation retirée de la version publique."""
import re
import sqlite3

from db.fiscal.refs_2072 import calculer_proposition_reintegration_copro, enregistrer_reintegration_copro

SOC = 'SOC-A2-PROP'
ANNEE = 2026
P229 = 123456
QP_NR = 4321
PROPOSITION_INTERNE = P229 - QP_NR

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, params)
        conn.commit()
    finally:
        conn.close()

def _semer(db):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) VALUES (?, 'SCI A2 proposition', 'IR', 0)", (SOC,))
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, recuperable, archive) "
             "VALUES ('DEP-A2-COPRO', '2025-06-30', 'Charges de copropriété', 'Appels de provisions syndic', ?, ?, 0, 0)",
         (P229, SOC))
    for suffixe, nom, lignes in (('A', 'Partielle Anne', [('Honoraires syndic', QP_NR), ('Assurance immeuble', 0)]),
                                 ('B', 'Absente Bruno', [])):
        id_bien, id_loc, id_reg = f'BIEN-A2-{suffixe}', f'LOC-A2-{suffixe}', f'REG-A2-{suffixe}'
        _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, statut_bien, archive) "
                 "VALUES (?, ?, ?, 70000, 6000, 45.0, 'Loué', 0)", (id_bien, SOC, f'{suffixe} rue du Syndic'))
        _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
                 "statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, charges_actuelles) "
                 "VALUES (?, ?, ?, '2023-01-01', '', 'Actif', 70000, 6000, 70000, 70000, 6000)", (id_loc, nom, id_bien))
        _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut, "
                 "notes, archive) VALUES (?, 2025, ?, 72000, 90000, 18000, 'Régularisé', '', 0)", (id_reg, id_loc))
        for ordre, (poste, qp) in enumerate(lignes):
            _sql(db, "INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
                     "montant_total_syndic, quote_part_locataire, notes) VALUES (?, ?, ?, 0, '', 0, ?, ?, '')",
                 (id_reg, ordre, poste, qp * 10, qp))

def _page(app_test, chemin):
    reponse = app_test.get(chemin)
    assert reponse.status_code == 200, chemin
    return reponse.get_data(as_text=True)

def _compact(html):
    """Documentation retirée de la version publique."""
    return re.sub(r'\s|&nbsp;|&#160;|&#8239;', '', html)

def _champ(html):
    i = html.index('id="reintegration-montant"')
    return html[html.rfind('<', 0, i):html.index('>', i) + 1]

def test_calcul_interne_inchange(db_test):
    _semer(db_test)
    resultat = calculer_proposition_reintegration_copro(SOC, ANNEE)
    assert resultat['proposition'] == 119135
    assert resultat['p229'] == 123456

def test_proposition_absente_de_la_2072(app_test, db_test):
    _semer(db_test)
    assert calculer_proposition_reintegration_copro(SOC, ANNEE)['proposition'] == 119135
    html = _page(app_test, f'/fiscal/2072/{SOC}?annee={ANNEE}')
    compact = _compact(html)
    assert '1191,35' not in compact and '1191.35' not in compact

    alerte_d8 = _compact('Des provisions de copropriété ont été déduites en 2025 (1 234,56')
    assert compact.count(alerte_d8) >= 1
    assert compact.count('1234,56') == compact.count(alerte_d8) and '1234.56' not in compact
    for libelle in ('Proposition calculée', 'Deux valeurs possibles', 'Composition :', 'Charges déductibles (quotes-parts',
                    'P229 (dépenses de copropriété'):
        assert libelle not in html, libelle

    for testid in ('fiscal-2072-reintegration-proposition', 'fiscal-2072-reintegration-composition',
                   'fiscal-2072-note-poste-non-deductible', 'fiscal-2072-fonds-valeurs'):
        assert testid not in html, testid
    assert 'diffère de la proposition' not in html and 'aucune des deux valeurs' not in html

def test_vue_de_l_ecran_sans_montant(app_test, db_test):
    """Documentation retirée de la version publique."""
    from routes.fiscal import _vue_cles_i
    _semer(db_test)
    vue = _vue_cles_i(calculer_proposition_reintegration_copro(SOC, ANNEE))
    assert vue['calculable'] is True and vue['p229_positif'] is True and vue['rnr_quote_parts_absentes'] is False
    for cle in ('proposition', 'p229', 'p229_brut', 'rnr', 'variantes'):
        assert cle not in vue, cle
    assert 123456 not in vue.values() and 119135 not in vue.values()

def test_proposition_absente_de_la_synthese_et_de_la_preparation(app_test, db_test):
    _semer(db_test)
    for chemin in (f'/fiscal?annee={ANNEE}', f'/fiscal/preparation?annee={ANNEE}'):
        compact = _compact(_page(app_test, chemin))
        assert '1191,35' not in compact and '1191.35' not in compact, chemin
        assert '1234,56' not in compact, chemin

def test_cles_i_toujours_affichees(app_test, db_test):
    _semer(db_test)
    html = _page(app_test, f'/fiscal/2072/{SOC}?annee={ANNEE}')
    assert html.count('data-testid="fiscal-2072-reintegration-qp-partielles"') == 1
    assert html.count('data-testid="fiscal-2072-qp-partielles-acquitter"') == 1
    assert html.count('data-testid="fiscal-2072-reintegration-ventilation-absente"') == 1
    assert 'Partielle Anne' in html and 'Absente Bruno' in html
    assert 'fiscal-2072-reintegration-section' in html

def test_champ_vide_sans_saisie(app_test, db_test):
    _semer(db_test)
    assert calculer_proposition_reintegration_copro(SOC, ANNEE)['proposition'] == 119135
    champ = _champ(_page(app_test, f'/fiscal/2072/{SOC}?annee={ANNEE}'))
    assert 'value=""' in champ or 'value=' not in champ
    assert '1191' not in champ

def test_champ_reaffiche_la_saisie(app_test, db_test):
    _semer(db_test)
    enregistrer_reintegration_copro(SOC, ANNEE, 32100, notes='', detail=None)
    champ = _champ(_page(app_test, f'/fiscal/2072/{SOC}?annee={ANNEE}'))
    assert 'value="321.00"' in champ
    assert '1191' not in champ

def test_ligne_225_garde_sa_proposition(app_test, db_test):
    """Documentation retirée de la version publique."""
    soc = 'SCI-A2-L225'
    _sql(db_test, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, siren, archive, regime_fiscal_2026) "
                  "VALUES (?, 'SCI fictive 225', 'IR', 'SCI', '000000000', 0, '2072-IR')", (soc,))
    _sql(db_test, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
                  "VALUES ('ASSO-A2', ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')", (soc,))
    _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, usage_bien, "
                  "type_lot, archive, gestion_deleguee, gestionnaire_nom) VALUES ('B-A2-225', ?, '1 rue B-A2-225', 50000, 8333, 40.0, "
                  "'habitation_nu', 'Appartement', 0, 0, '')", (soc,))
    _sql(db_test, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
                  "statut_locataire, loyer_hc_bail, charges_bail, archive) VALUES ('L-A2-225', 'Locataire L-A2-225', 'B-A2-225', "
                  "'2025-01-01', '2026-12-31', 'Sorti', 50000, 8333, 0)")
    _sql(db_test, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut, "
                  "archive) VALUES ('R-L-A2-225', 2026, 'L-A2-225', 100000, 120000, 20000, 'Régularisé', 0)")
    for m in range(1, 13):
        charges = 8333 if m < 12 else 8337
        _sql(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
                      "total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) "
                      "VALUES (?, ?, 'L-A2-225', 50000, ?, ?, ?, ?, 'Soldé', 0)",
             (f'F-A2-225-{m:02d}', f'2026-{m:02d}', charges, 50000 + charges, 50000 + charges, f'2026-{m:02d}-05'))
    html = _page(app_test, f'/fiscal/2072/{soc}?annee={ANNEE}')
    assert 'data-testid="fiscal-2072-proposition-depart"' in html
    assert 'value="200.00"' in html
