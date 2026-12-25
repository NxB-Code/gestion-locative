"""Documentation retirée de la version publique."""
import csv
import io
import sqlite3
import zipfile

import pytest

SOC_IR, SOC_IS = 'K2-IR', 'K2-IS'
B1, B2, BI = 'K2-B1', 'K2-B2', 'K2-BI'
ENTETE_DEDUCTIBLE = 'montant_deductible_centimes'

TOTAL_IR = 509444

DEP_2026 = {f'K2-D{i}' for i in (1, 2, 3, 4, 5, 6, 7, 8, 13, 14)}

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        resultat = conn.execute(requete, params).fetchall()
        conn.commit()
        return resultat
    finally:
        conn.close()

def _inserer(db, table, **champs):
    _sql(db, f"INSERT INTO {table} ({', '.join(champs)}) VALUES ({', '.join('?' * len(champs))})",
         tuple(champs.values()))

def _societe(db, id_soc, regime, cloture='31/12', forme='SCI'):
    _inserer(db, 'societes', id_societe=id_soc, nom_societe='SCI ' + id_soc, regime_fiscal=regime, archive=0,
             siren='123456789', forme_juridique=forme, date_cloture_exercice=cloture)
    _inserer(db, 'associes', id_associe='ASSO-' + id_soc, id_societe=id_soc, nom_complet='Associé Unique',
             pourcentage=100.0, statut='Actif')

def _bien(db, id_bien, id_soc):
    _inserer(db, 'biens', id_bien=id_bien, id_societe=id_soc, adresse_complete='Adresse ' + id_bien,
             loyer_hc_base=70000, charges_base=5000, surface_m2=40, statut_bien='Loué', archive=0)

def _depense(db, id_dep, date, categorie, montant, soc, bien, **plus):
    champs = dict(id_depense=id_dep, date_depense=date, categorie=categorie, libelle='Libellé ' + id_dep,
                  montant=montant, id_societe=soc, id_bien=bien, fournisseur='Fournisseur ' + id_dep,
                  reference='FAC-' + id_dep, recuperable=0, archive=0)
    champs.update(plus)
    _inserer(db, 'depenses', **champs)

def _travail(db, id_tra, bien, montant, **plus):
    champs = dict(id_travaux=id_tra, id_bien=bien, description='Travail ' + id_tra, prestataire='Artisan ' + id_tra,
                  montant_ht=montant, montant_ttc=montant, type_travaux='Entretien', statut='Terminé',
                  deductible=1, archive=0, date_debut='', date_fin='', date_paiement='')
    champs.update(plus)
    _inserer(db, 'travaux', **champs)

@pytest.fixture
def base_ir(db_test):
    _societe(db_test, SOC_IR, 'IR')
    _bien(db_test, B1, SOC_IR)
    _bien(db_test, B2, SOC_IR)
    d = db_test
    _depense(d, 'K2-D1', '2026-01-01', 'Assurance', 33333, SOC_IR, B1)
    _depense(d, 'K2-D2', '2026-03-10', 'Taxe foncière', 120000, SOC_IR, B1, part_teom=15000, rapproche=1,
             id_ligne_bancaire='K2-LS1')
    _depense(d, 'K2-D3', '2026-04-02', 'Travaux / Entretien', 80000, SOC_IR, B2)
    _depense(d, 'K2-D4', '2026-05-05', 'Charges de copropriété', 40000, SOC_IR, B1)
    _depense(d, 'K2-D5', '2026-05-06', 'Charges de copropriété', 30000, SOC_IR, B1, recuperable=1)
    _depense(d, 'K2-D6', '2026-06-01', 'Autre', 7777, SOC_IR, B1)
    _depense(d, 'K2-D7', '2026-07-01', 'Distribution aux associés (non déductible)', 5555, SOC_IR, B1)
    _depense(d, 'K2-D8', '2026-12-31', 'Frais de gestion', 11111, SOC_IR, B1)
    _depense(d, 'K2-D9', '2025-12-31', 'Assurance', 99900, SOC_IR, B1)
    _depense(d, 'K2-D10', '2027-01-01', 'Assurance', 88800, SOC_IR, B1)
    _depense(d, 'K2-D11', '2026-08-01', 'Assurance', 77700, SOC_IR, B1, archive=1)
    _travail(d, 'K2-T1', B1, 150000, date_debut='2026-09-01', date_fin='2026-10-15', date_paiement='2026-10-20')
    _travail(d, 'K2-T2', B1, 60000, date_debut='2025-11-01', date_fin='2025-12-20', date_paiement='2025-12-31')
    _travail(d, 'K2-T3', B1, 45000, date_debut='2026-08-01', date_fin='2026-09-01')
    _travail(d, 'K2-T4', B1, 33000, date_debut='2026-02-01', date_fin='2026-02-02', date_paiement='2026-02-02',
             deductible=0)

    _travail(d, 'K2-T5', B1, 70000, date_debut='2025-11-15', date_fin='2025-12-20', date_paiement='2026-01-10')
    _travail(d, 'K2-T6', B1, 55000, date_debut='2026-11-01', date_fin='2026-12-20', date_paiement='2027-01-05')

    _depense(d, 'K2-D13', '2026-06-15', 'Taxe foncière', 10000, SOC_IR, B1, part_teom=25000)
    _depense(d, 'K2-D14', '2026-06-16', 'Taxe foncière', 20000, SOC_IR, B1, part_teom=-500)
    return d

@pytest.fixture
def base_is(db_test):
    _societe(db_test, SOC_IS, 'IS', cloture='30/06')
    _bien(db_test, BI, SOC_IS)
    d = db_test
    _depense(d, 'K2-I1', '2025-06-30', 'Assurance', 11100, SOC_IS, BI)
    _depense(d, 'K2-I2', '2025-07-01', 'Assurance', 22200, SOC_IS, BI)
    _depense(d, 'K2-I3', '2026-06-30', 'Taxe foncière', 33300, SOC_IS, BI, part_teom=3000)
    _depense(d, 'K2-I4', '2026-07-01', 'Assurance', 44400, SOC_IS, BI)
    _depense(d, 'K2-I5', '2026-01-15', 'Autre', 5000, SOC_IS, BI)
    _depense(d, 'K2-I6', '2026-02-01', "Prix ou frais d'acquisition, rente viagère (non déductible)", 6000,
             SOC_IS, BI)
    _travail(d, 'K2-TI1', BI, 90000, date_debut='2025-07-01', date_fin='2025-08-01')
    _travail(d, 'K2-TI2', BI, 12000, date_debut='2026-07-01', date_fin='2026-08-01')
    _travail(d, 'K2-TI3', BI, 21000, date_debut='', date_fin='2026-03-01')
    _travail(d, 'K2-TI4', BI, 15000, date_debut='2026-01-01', statut='En cours')
    _travail(d, 'K2-TI5', BI, 18000, date_debut='2026-02-01', amortissable=1)
    return d

def _csv(app_test, soc, annee, id_bien=None):
    url = f'/comptabilite-controle/export.csv?id_societe={soc}&annee={annee}' + (f'&id_bien={id_bien}' if id_bien else '')
    rep = app_test.get(url)
    assert rep.status_code == 200
    lignes = list(csv.reader(io.StringIO(rep.data.decode('utf-8').lstrip('\ufeff')), delimiter=';'))
    return lignes[0], [dict(zip(lignes[0], r)) for r in lignes[1:]]

def _somme_deductible(lignes):
    return sum(int(l[ENTETE_DEDUCTIBLE]) for l in lignes if l[ENTETE_DEDUCTIBLE] != '')

def test_csv_ir_total_deductible_egale_l_ecran_fiscal_2072(app_test, base_ir):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072
    entete, lignes = _csv(app_test, SOC_IR, 2026)
    assert ENTETE_DEDUCTIBLE in entete and 'ligne_fiscale' in entete
    total_csv = _somme_deductible(lignes)
    s = get_synthese_2072(SOC_IR, 2026)['lignes']
    autres = sum(s[k]['montant'] for k in ('2e', '2f', '2h'))
    assert autres == 0
    total_ecran = sum(s[k]['montant'] for k in ('2a', '2b', '2c', '2d', '2g', '3'))
    assert total_csv == total_ecran == TOTAL_IR
    brut = sum(int(l['montant_centimes']) for l in lignes if l['type_operation'] in ('depense', 'travaux'))
    assert brut != total_csv

def test_csv_ir_travaux_du_module_sont_dans_le_csv_avec_leur_date(app_test, base_ir):
    """Documentation retirée de la version publique."""
    _entete, lignes = _csv(app_test, SOC_IR, 2026)
    travaux = {l['lien_document']: l for l in lignes if l['type_operation'] == 'travaux'}
    assert set(travaux) == {'K2-T1', 'K2-T3', 'K2-T4', 'K2-T5'}
    assert travaux['K2-T1']['date_iso'] == '2026-10-20'
    assert travaux['K2-T1'][ENTETE_DEDUCTIBLE] == '150000'
    assert travaux['K2-T1']['sens'] == 'sortant'
    assert '2072 ligne 2b' in travaux['K2-T1']['ligne_fiscale']

    assert travaux['K2-T3'][ENTETE_DEDUCTIBLE] == '0' and 'sans date de paiement' in travaux['K2-T3']['ligne_fiscale']
    assert travaux['K2-T3']['sens'] == 'information'
    assert travaux['K2-T4'][ENTETE_DEDUCTIBLE] == '0' and 'non déductible' in travaux['K2-T4']['ligne_fiscale']

    assert 'K2-T2' not in travaux and 'K2-T6' not in travaux

    assert travaux['K2-T5']['date_iso'] == '2026-01-10' and travaux['K2-T5'][ENTETE_DEDUCTIBLE] == '70000'

SOC_P, BP1, BP2 = 'K2-P', 'K2-P1', 'K2-P2'

@pytest.fixture
def base_par(db_test):
    _societe(db_test, SOC_P, 'IR')
    _bien(db_test, BP1, SOC_P)
    _bien(db_test, BP2, SOC_P)
    return db_test

def _parite(app_test, annee, soc=SOC_P):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072
    _entete, lignes = _csv(app_test, soc, annee)
    s = get_synthese_2072(soc, annee)['lignes']
    ecran = sum(s[k]['montant'] for k in ('2a', '2b', '2c', '2d', '2g', '3'))
    assert _somme_deductible(lignes) == ecran, (annee, s)
    return lignes, ecran

def _ligne(lignes, motif):
    trouvees = [l for l in lignes if motif in l['libelle'] or l['lien_document'] == motif]
    assert len(trouvees) == 1, motif
    return trouvees[0]

def test_parite_paire_liee_meme_annee_la_depense_porte_la_deduction(app_test, base_par):
    """Documentation retirée de la version publique."""
    _depense(base_par, 'K2-PD1', '2026-05-10', 'Travaux / Entretien', 80000, SOC_P, BP1, id_travaux='K2-PT1')
    _travail(base_par, 'K2-PT1', BP1, 90000, date_paiement='2026-05-12')
    lignes, ecran = _parite(app_test, 2026)
    assert ecran == 80000
    assert _ligne(lignes, 'K2-PD1')[ENTETE_DEDUCTIBLE] == '80000'
    travail = _ligne(lignes, 'K2-PT1')
    assert travail[ENTETE_DEDUCTIBLE] == '0' and travail['sens'] == 'information'
    assert 'payé par la dépense K2-PD1 (non déduit ici)' in travail['ligne_fiscale']
    assert travail['montant_centimes'] == '90000'

def test_parite_paire_liee_a_cheval_sur_deux_annees_l_annee_de_la_depense_gagne(app_test, base_par):
    """Documentation retirée de la version publique."""
    _depense(base_par, 'K2-PD2', '2026-12-20', 'Travaux / Entretien', 70000, SOC_P, BP1, id_travaux='K2-PT2')
    _travail(base_par, 'K2-PT2', BP1, 66000, date_paiement='2027-01-10')
    lignes_2026, ecran_2026 = _parite(app_test, 2026)
    assert ecran_2026 == 70000 and _ligne(lignes_2026, 'K2-PD2')[ENTETE_DEDUCTIBLE] == '70000'
    assert not [l for l in lignes_2026 if l['lien_document'] == 'K2-PT2']
    lignes_2027, ecran_2027 = _parite(app_test, 2027)
    assert ecran_2027 == 0
    travail = _ligne(lignes_2027, 'K2-PT2')
    assert travail[ENTETE_DEDUCTIBLE] == '0' and travail['date_iso'] == '2027-01-10'
    assert 'payé par la dépense K2-PD2 (non déduit ici)' in travail['ligne_fiscale']
    assert not [l for l in lignes_2027 if l['type_operation'] == 'depense']

def test_parite_travail_seul_et_depense_seule(app_test, base_par):
    _travail(base_par, 'K2-PT3', BP1, 55000, date_paiement='2026-03-03')
    _depense(base_par, 'K2-PD3', '2026-04-04', 'Travaux / Entretien', 44000, SOC_P, BP2)
    lignes, ecran = _parite(app_test, 2026)
    assert ecran == 99000
    assert _ligne(lignes, 'K2-PT3')[ENTETE_DEDUCTIBLE] == '55000' and _ligne(lignes, 'K2-PD3')[ENTETE_DEDUCTIBLE] == '44000'

    _depense(base_par, 'K2-PD4', '2026-04-05', 'Travaux / Entretien', 11000, SOC_P, BP1, id_travaux='K2-PT3', archive=1)
    lignes, ecran = _parite(app_test, 2026)
    assert ecran == 99000 and _ligne(lignes, 'K2-PT3')[ENTETE_DEDUCTIBLE] == '55000'

def test_parite_travail_annule(app_test, base_par):
    """Documentation retirée de la version publique."""
    _travail(base_par, 'K2-PT5', BP1, 33000, statut='Annulé', date_paiement='2026-04-04')
    _travail(base_par, 'K2-PT6', BP1, 21000, statut='Annulé', date_fin='2026-06-01')
    lignes, ecran = _parite(app_test, 2026)
    assert ecran == 33000
    assert _ligne(lignes, 'K2-PT5')[ENTETE_DEDUCTIBLE] == '33000'
    sans_date = _ligne(lignes, 'K2-PT6')
    assert sans_date[ENTETE_DEDUCTIBLE] == '0' and 'sans date de paiement' in sans_date['ligne_fiscale']

def test_parite_bien_prete_gratuitement_charges_a_zero(app_test, base_par):
    """Documentation retirée de la version publique."""
    _inserer(base_par, 'biens_prets_gratuits', id_bien=BP1, date_debut='2025-06-01', date_fin='', occupant='Occupant K2',
             archive=0)
    _depense(base_par, 'K2-PD7', '2026-02-02', 'Assurance', 20000, SOC_P, BP1)
    _travail(base_par, 'K2-PT7', BP1, 15000, date_paiement='2026-03-03')
    _depense(base_par, 'K2-PD8', '2026-02-03', 'Assurance', 7000, SOC_P, BP2)

    _depense(base_par, 'K2-PD10', '2026-02-04', "Intérêts d'emprunt", 123456, SOC_P, BP1)
    rep = app_test.post('/emprunts/creer', data={'societe': SOC_P, 'libelle': 'Prêt P1', 'capital': '2000,00',
                                                  'id_bien': BP1, 'preteur': 'Banque test'})
    assert rep.status_code == 302
    tableau = '\n'.join(('Date\tCapital amorti\tIntérêts\tCapital restant dû', '20/01/2026\t1 000,00\t47,31\t1 000,00',
                         '20/02/2026\t1 000,00\t29,13\t0,00'))
    assert app_test.post(f"/emprunts/{rep.headers['Location'].rsplit('/', 1)[-1]}/tableau",
                         data={'collage': tableau}).status_code == 302
    lignes, ecran = _parite(app_test, 2026)
    assert not [l for l in lignes if l['type_operation'] == 'interets_emprunt_tableau']
    assert ecran == 7000
    for repere in ('K2-PD7', 'K2-PT7'):
        ligne = _ligne(lignes, repere)
        assert ligne[ENTETE_DEDUCTIBLE] == '0' and 'prêté gratuitement' in ligne['ligne_fiscale']
    assert _ligne(lignes, 'K2-PD8')[ENTETE_DEDUCTIBLE] == '7000'

    _sql(base_par, "UPDATE biens_prets_gratuits SET archive = 1")
    lignes, ecran = _parite(app_test, 2026)
    assert ecran == 42000 + 7644 and _ligne(lignes, 'K2-PD7')[ENTETE_DEDUCTIBLE] == '20000'

def test_parite_societe_dont_tous_les_biens_sont_pretes_la_part_societe_est_retiree(app_test, base_par):
    """Documentation retirée de la version publique."""
    _societe(base_par, 'K2-Q', 'IR')
    _bien(base_par, 'K2-Q1', 'K2-Q')
    _inserer(base_par, 'biens_prets_gratuits', id_bien='K2-Q1', date_debut='2025-01-01', date_fin='', occupant='Occupant Q',
             archive=0)
    _depense(base_par, 'K2-QD1', '2026-02-02', 'Assurance', 10000, 'K2-Q', 'K2-Q1')
    _depense(base_par, 'K2-QD2', '2026-02-03', 'Assurance', 2000, 'K2-Q', '')
    _depense(base_par, 'K2-QD3', '2026-02-04', 'Assurance', 300, 'K2-Q', BP1)
    lignes, ecran = _parite(app_test, 2026, soc='K2-Q')
    assert ecran == 0
    for repere in ('K2-QD1', 'K2-QD2', 'K2-QD3'):
        assert _ligne(lignes, repere)[ENTETE_DEDUCTIBLE] == '0' and 'prêté gratuitement' in _ligne(lignes, repere)['ligne_fiscale']
    _sql(base_par, "UPDATE biens_prets_gratuits SET archive = 1")
    _lignes, ecran = _parite(app_test, 2026, soc='K2-Q')
    assert ecran == 12300

def _ecran_2044(soc, annee):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044
    lignes = get_synthese_2044(soc, annee)['lignes']
    return sum(lignes[k]['montant'] for k in ('221', '223', '224', '227', '229', '250'))

def _semer_pp_avec_meuble(db, forme, client):
    """Documentation retirée de la version publique."""
    _societe(db, 'K2-PP', 'IR', forme=forme)
    _bien(db, 'K2-N1', 'K2-PP')
    _bien(db, 'K2-M1', 'K2-PP')
    _sql(db, "UPDATE biens SET regime_location = 'Vide' WHERE id_bien = 'K2-N1'")
    _sql(db, "UPDATE biens SET regime_location = 'Meublé' WHERE id_bien = 'K2-M1'")
    _depense(db, 'K2-PN1', '2026-03-03', 'Taxe foncière', 91000, 'K2-PP', 'K2-N1', part_teom=0)
    _depense(db, 'K2-PN2', '2026-03-04', 'Assurance', 1000, 'K2-PP', '')
    _depense(db, 'K2-PM1', '2026-03-05', 'Taxe foncière', 52000, 'K2-PP', 'K2-M1', part_teom=0)
    _depense(db, 'K2-PM2', '2026-03-06', 'Assurance', 12000, 'K2-PP', 'K2-M1')
    _depense(db, 'K2-PM3', '2026-03-07', "Intérêts d'emprunt", 30000, 'K2-PP', 'K2-M1')
    _travail(db, 'K2-TM9', 'K2-M1', 40000, date_paiement='2026-04-04')
    _inserer(db, 'versements_gestionnaire', id_versement='K2-VM1', id_bien='K2-M1', date_versement='2026-07-07',
             periode_debut='2026-06-01', periode_fin='2026-06-30', loyer_brut_encaisse=50000,
             honoraires_gestionnaire=7777, autres_retenues=0, montant_net_recu=42223)

    rep = client.post('/emprunts/creer', data={'societe': 'K2-PP', 'libelle': 'Prêt M1', 'capital': '2000,00',
                                               'id_bien': 'K2-M1', 'preteur': 'Banque test'})
    assert rep.status_code == 302
    tableau = '\n'.join(('Date\tCapital amorti\tIntérêts\tCapital restant dû', '20/01/2026\t1 000,00\t47,31\t1 000,00',
                         '20/02/2026\t1 000,00\t29,13\t0,00'))
    assert client.post(f"/emprunts/{rep.headers['Location'].rsplit('/', 1)[-1]}/tableau",
                       data={'collage': tableau}).status_code == 302

def test_parite_personne_physique_le_meuble_sort_de_la_2044_et_de_l_export(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_pp_avec_meuble(db_test, 'Nom propre', app_test)
    _entete, lignes = _csv(app_test, 'K2-PP', 2026)
    assert _somme_deductible(lignes) == _ecran_2044('K2-PP', 2026) == 91000 + 1000
    for repere in ('K2-PM1', 'K2-PM2', 'K2-PM3', 'K2-TM9'):
        ligne = _ligne(lignes, repere)
        assert ligne[ENTETE_DEDUCTIBLE] == '0' and 'Location meublée : BIC, hors 2044 (art. 35 CGI)' in ligne['ligne_fiscale']
    honoraires = [l for l in lignes if l['type_operation'] == 'honoraires_gestionnaire_deductibles']
    assert honoraires == []
    assert _ligne(lignes, 'K2-PN1')[ENTETE_DEDUCTIBLE] == '91000' and _ligne(lignes, 'K2-PN2')[ENTETE_DEDUCTIBLE] == '1000'

    assert not [l for l in lignes if l['type_operation'] == 'interets_emprunt_tableau']

    _e, feuille = _lignes_feuille(_excel({'id_societe': 'K2-PP'})['Dépenses'])
    par_id = {l['ID']: l for l in feuille if l['Origine'] in ('Dépense', 'Travail')}
    for repere in ('K2-PM1', 'K2-PM2', 'K2-PM3', 'K2-TM9'):
        assert par_id[repere]['Montant déductible (EUR)'] == 0 and 'hors 2044' in par_id[repere]['Ligne fiscale']
    assert par_id['K2-PN1']['Montant déductible (EUR)'] == 910.0

def test_parite_societe_civile_avec_meuble_aucun_retrait(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_pp_avec_meuble(db_test, 'SCI', app_test)
    _entete, lignes = _csv(app_test, 'K2-PP', 2026)
    attendu = 91000 + 1000 + 52000 + 12000 + 7644 + 40000 + 7777
    assert _somme_deductible(lignes) == _ecran_2044('K2-PP', 2026) == attendu
    assert _ligne(lignes, 'K2-PM1')[ENTETE_DEDUCTIBLE] == '52000' and _ligne(lignes, 'K2-TM9')[ENTETE_DEDUCTIBLE] == '40000'
    assert [l[ENTETE_DEDUCTIBLE] for l in lignes if l['type_operation'] == 'honoraires_gestionnaire_deductibles'] == ['7777']

def test_parite_honoraires_de_gestion_deleguee_221(app_test, base_par):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044
    _inserer(base_par, 'versements_gestionnaire', id_versement='K2-V1', id_bien=BP1, date_versement='2027-01-05',
             periode_debut='2026-10-01', periode_fin='2026-12-31', loyer_brut_encaisse=300000,
             honoraires_gestionnaire=12345, autres_retenues=0, montant_net_recu=287655)
    _depense(base_par, 'K2-PD9', '2026-05-05', 'Assurance', 5000, SOC_P, BP1)
    lignes, ecran = _parite(app_test, 2026)
    honoraires = [l for l in lignes if l['type_operation'] == 'honoraires_gestionnaire_deductibles']
    assert [(l['lien_document'], l[ENTETE_DEDUCTIBLE], l['date_iso']) for l in honoraires] == [('K2-V1', '12345', '2026-12-31')]
    assert '2072 ligne 2d' in honoraires[0]['ligne_fiscale'] and honoraires[0]['sens'] == 'information'
    assert ecran == 5000 + 12345 == 5000 + get_synthese_2044(SOC_P, 2026)['gestion_deleguee']['honoraires']

    from db.fiscal import get_synthese_2072
    assert get_synthese_2072(SOC_P, 2026)['lignes']['2f']['montant'] == 2000

    lignes_2027, ecran_2027 = _parite(app_test, 2027)
    assert not [l for l in lignes_2027 if l['type_operation'] == 'honoraires_gestionnaire_deductibles'] and ecran_2027 == 0
    _entete, lignes_b2 = _csv(app_test, SOC_P, 2026, id_bien=BP2)
    assert not [l for l in lignes_b2 if l['type_operation'] == 'honoraires_gestionnaire_deductibles']

def test_excel_la_paire_liee_suit_le_moteur_la_depense_porte_le_travail_est_a_zero(base_par):
    _depense(base_par, 'K2-PD11', '2026-12-20', 'Travaux / Entretien', 70000, SOC_P, BP1, id_travaux='K2-PT11')
    _travail(base_par, 'K2-PT11', BP1, 66000, date_paiement='2027-01-10')
    _e, lignes = _lignes_feuille(_excel({'id_societe': SOC_P})['Dépenses'])
    par_id = {l['ID']: l for l in lignes if l['Origine'] in ('Dépense', 'Travail')}
    assert par_id['K2-PD11']['Montant déductible (EUR)'] == 700.0
    assert par_id['K2-PT11']['Montant déductible (EUR)'] == 0 and par_id['K2-PT11']['Montant (EUR)'] == 660.0
    assert 'payé par la dépense K2-PD11 (non déduit ici)' in par_id['K2-PT11']['Ligne fiscale']

def test_parite_base_ir_avec_une_paire_liee(app_test, base_ir):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072
    _sql(base_ir, "UPDATE depenses SET id_travaux = 'K2-T1' WHERE id_depense = 'K2-D3'")
    _entete, lignes = _csv(app_test, SOC_IR, 2026)
    s = get_synthese_2072(SOC_IR, 2026)['lignes']
    assert _somme_deductible(lignes) == sum(s[k]['montant'] for k in ('2a', '2b', '2c', '2d', '2g', '3')) == TOTAL_IR - 150000

    _sql(base_ir, "UPDATE depenses SET id_travaux = 'K2-T4' WHERE id_depense = 'K2-D4'")
    _entete, lignes = _csv(app_test, SOC_IR, 2026)
    assert [l for l in lignes if l['libelle'].startswith('Libellé K2-D4')][0][ENTETE_DEDUCTIBLE] == '40000'
    assert _somme_deductible(lignes) == TOTAL_IR - 150000

def test_csv_ir_autre_est_a_classer_pas_charge_non_recuperable(app_test, base_ir):
    _entete, lignes = _csv(app_test, SOC_IR, 2026)
    autre = [l for l in lignes if l['libelle'].startswith('Libellé K2-D6')][0]
    assert autre['categorie_libelle'] == 'à classer (non déduit)'
    assert autre[ENTETE_DEDUCTIBLE] == '0' and autre['ligne_fiscale'] == 'à classer (non déduit)'
    assert 'non recuperable' not in autre['categorie_libelle']

    distribution = [l for l in lignes if l['libelle'].startswith('Libellé K2-D7')][0]
    assert distribution['categorie_libelle'] == 'non déductible (choix du bailleur)'
    assert distribution[ENTETE_DEDUCTIBLE] == '0'

    recup = [l for l in lignes if l['libelle'].startswith('Libellé K2-D5')][0]
    assert recup[ENTETE_DEDUCTIBLE] == '0' and 'récupérable' in recup['ligne_fiscale']
    assert recup['categorie_libelle'] == 'Appel de fonds syndic'

    assert not [l for l in lignes if l['type_operation'] == 'depense' and 'non recuperable' in l['categorie_libelle']]

def test_csv_ir_dates_frontieres_et_archivees(app_test, base_ir):
    _entete, lignes = _csv(app_test, SOC_IR, 2026)
    dep = {l['libelle'].split()[1]: l for l in lignes if l['type_operation'].startswith('depense')}
    assert set(dep) == DEP_2026
    assert dep['K2-D1']['date_iso'] == '2026-01-01' and dep['K2-D8']['date_iso'] == '2026-12-31'
    assert all(l['date_iso'] for l in dep.values())

    assert dep['K2-D2']['montant_centimes'] == '120000' and dep['K2-D2'][ENTETE_DEDUCTIBLE] == '105000'
    assert '2044 ligne 227' in dep['K2-D2']['ligne_fiscale'] and '2072 ligne 2a' in dep['K2-D2']['ligne_fiscale']
    assert dep['K2-D2']['statut_rapprochement'] == 'rapproche' and dep['K2-D2']['id_bien'] == B1

    assert dep['K2-D13'][ENTETE_DEDUCTIBLE] == '0' and dep['K2-D14'][ENTETE_DEDUCTIBLE] == '20000'

def test_csv_micro_foncier_ne_deduit_aucune_charge_reelle(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, 'K2-MIC', 'Micro-foncier')
    _bien(db_test, 'K2-BM', 'K2-MIC')
    _depense(db_test, 'K2-M1', '2026-03-03', 'Assurance', 5000, 'K2-MIC', 'K2-BM')
    _travail(db_test, 'K2-TM1', 'K2-BM', 8000, date_paiement='2026-04-04')
    _entete, lignes = _csv(app_test, 'K2-MIC', 2026)
    ops = [l for l in lignes if l['type_operation'] in ('depense', 'travaux')]
    assert len(ops) == 2 and all(l[ENTETE_DEDUCTIBLE] == '0' for l in ops)
    assert all('Micro-foncier' in l['ligne_fiscale'] for l in ops) and _somme_deductible(lignes) == 0
    assert {l['montant_centimes'] for l in ops} == {'5000', '8000'}

    _societe(db_test, 'K2-REEL', 'IR')
    _bien(db_test, 'K2-BR', 'K2-REEL')
    _depense(db_test, 'K2-R1', '2026-03-03', 'Assurance', 5000, 'K2-REEL', 'K2-BR')
    _entete, lignes = _csv(app_test, 'K2-REEL', 2026)
    assert _somme_deductible(lignes) == 5000

def test_csv_ir_filtre_bien_ne_garde_que_les_lignes_du_bien(app_test, base_ir):
    _entete, lignes = _csv(app_test, SOC_IR, 2026, id_bien=B2)
    ops = [l for l in lignes if l['type_operation'] in ('depense', 'travaux')]
    assert [l['libelle'].split()[1] for l in ops] == ['K2-D3'] and _somme_deductible(lignes) == 80000

def test_csv_is_suit_l_exercice_et_egale_le_moteur(app_test, base_is, db_test):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.fiscal._commun import _depenses_reelles_par_case
    from db.fiscal.amortissements import travaux_engages_par_bien
    _entete, lignes = _csv(app_test, SOC_IS, 2026)
    dep = {l['libelle'].split()[1]: l for l in lignes if l['type_operation'].startswith('depense')}
    assert set(dep) == {'K2-I2', 'K2-I3', 'K2-I5', 'K2-I6'}
    assert dep['K2-I3'][ENTETE_DEDUCTIBLE] == '33300'
    assert dep['K2-I5']['ligne_fiscale'] == 'à classer (non déduit)'
    assert dep['K2-I6']['ligne_fiscale'] == 'à classer (non déduit)'
    travaux = {l['lien_document']: l for l in lignes if l['type_operation'] == 'travaux'}
    assert set(travaux) == {'K2-TI1', 'K2-TI3', 'K2-TI4', 'K2-TI5'}
    assert travaux['K2-TI3']['date_iso'] == '2026-03-01'
    assert travaux['K2-TI4'][ENTETE_DEDUCTIBLE] == '0' and travaux['K2-TI5'][ENTETE_DEDUCTIBLE] == '0'
    assert 'amortissable' in travaux['K2-TI5']['ligne_fiscale']
    with get_db_context() as conn:
        _par_bien, totaux, _nm = _depenses_reelles_par_case(conn, SOC_IS, 2026, regime='bic_is',
                                                            bornes=('2025-07-01', '2026-06-30'))
        engage = sum(travaux_engages_par_bien(conn, SOC_IS, '2025-07-01', '2026-06-30').values())
    assert _somme_deductible(lignes) == sum(totaux.values()) + engage == 166500

def _note_periode(lignes):
    return [l for l in lignes if l['type_operation'] == 'information_periode']

def test_csv_is_dit_la_periode_mixte_et_l_exercice_incomplet(app_test, base_is):
    """Documentation retirée de la version publique."""
    _entete, lignes = _csv(app_test, SOC_IS, 2026)
    note = _note_periode(lignes)
    assert len(note) == 1
    n = note[0]
    assert n['sens'] == 'information' and n['montant_centimes'] == '0' and n[ENTETE_DEDUCTIBLE] == ''
    assert ("Dépenses et travaux de l'exercice du 01/07/2025 au 30/06/2026 ; loyers et provisions des sections "
            "ci-dessus sur l'année civile 2026") in n['libelle']
    assert "ne contient des données qu'à partir du 01/01/2026 : exercice incomplet" in n['libelle']

    ops = [i for i, l in enumerate(lignes) if l['type_operation'] in ('depense', 'travaux')]
    assert ops and lignes.index(n) < min(ops)

    _sql(base_is, "UPDATE societes SET date_cloture_exercice = '30/09' WHERE id_societe = ?", (SOC_IS,))
    _sql(base_is, "INSERT INTO parametres VALUES ('annee_plancher_saisie', '2025', '')")
    _entete, lignes = _csv(app_test, SOC_IS, 2026)
    libelle = _note_periode(lignes)[0]['libelle']
    assert "l'exercice du 01/10/2025 au 30/09/2026" in libelle
    assert 'exercice incomplet' not in libelle

def test_csv_pas_de_note_de_periode_pour_l_ir_ni_pour_un_exercice_civil_complet(app_test, base_ir, db_test):
    _entete, lignes = _csv(app_test, SOC_IR, 2026)
    assert _note_periode(lignes) == []
    _societe(db_test, 'K2-ISC', 'IS', cloture='31/12')
    _bien(db_test, 'K2-BC', 'K2-ISC')
    _depense(db_test, 'K2-C1', '2026-03-03', 'Assurance', 5000, 'K2-ISC', 'K2-BC')
    _entete, lignes = _csv(app_test, 'K2-ISC', 2026)
    assert _note_periode(lignes) == [] and _somme_deductible(lignes) == 5000

    _sql(db_test, "UPDATE societes SET date_cloture_exercice = '30/06' WHERE id_societe = 'K2-ISC'")
    _entete, lignes = _csv(app_test, 'K2-ISC', 2026)
    assert len(_note_periode(lignes)) == 1

@pytest.mark.parametrize('montant, part', [
    (100000.6, 15000),
    (100000.4, 15000),
    (10000, 25000),
    (20000, -500),
    (30000, None),
    (0.4, 100),
], ids=['arrondi_haut', 'arrondi_bas', 'part_trop_grande', 'part_negative', 'part_absente', 'montant_nul'])
def test_teom_une_seule_formule_pour_le_moteur_et_l_export(app_test, base_par, montant, part):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072
    _depense(base_par, 'K2-TE1', '2026-04-04', 'Taxe foncière', montant, SOC_P, BP1, part_teom=part)
    lignes, ecran = _parite(app_test, 2026)
    attendu = int(round(montant)) - (0 if part is None else min(max(int(part), 0), max(int(round(montant)), 0)))
    assert ecran == attendu
    assert _sql(base_par, "SELECT typeof(montant) FROM depenses WHERE id_depense = 'K2-TE1'")[0][0] == (
        'real' if montant != int(montant) else 'integer')
    assert int(_ligne(lignes, 'K2-TE1')[ENTETE_DEDUCTIBLE]) == attendu
    assert get_synthese_2072(SOC_P, 2026)['lignes']['2a']['montant'] == attendu

def test_teom_retenue_ne_change_aucun_montant_du_moteur():
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import teom_retenue
    for montant in (-500, 0, 1, 99, 100000, 100001):
        for part in (None, -10, 0, 1, 50, 99, 100, 100001, 250000, 150.7):
            ancien = 0 if part is None else min(max(int(part), 0), max(montant, 0))
            assert teom_retenue(montant, part) == ancien, (montant, part)

    assert int(100000.6) != int(round(100000.6))

def test_csv_les_lignes_hors_depenses_gardent_leurs_colonnes_et_les_deux_neuves_vides(app_test, base_ir):
    entete, lignes = _csv(app_test, SOC_IR, 2026)

    assert entete[-3:] == [ENTETE_DEDUCTIBLE, 'ligne_fiscale', 'analytique'] and len(entete) == 17
    autres = [l for l in lignes if l['type_operation'] not in ('depense', 'depense_liee_travaux', 'travaux',
                                                              'interets_emprunt_tableau')]
    assert all(l[ENTETE_DEDUCTIBLE] == '' for l in autres)

def test_csv_ir_l_ecart_du_tableau_d_emprunt_est_une_ligne_a_part_et_la_parite_tient(app_test, base_ir):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072
    _depense(base_ir, 'K2-D12', '2026-02-02', "Intérêts d'emprunt", 123456, SOC_IR, B1)
    _entete, lignes = _csv(app_test, SOC_IR, 2026)
    assert not [l for l in lignes if l['type_operation'] == 'interets_emprunt_tableau']
    assert _somme_deductible(lignes) == TOTAL_IR + 123456
    rep = app_test.post('/emprunts/creer', data={'societe': SOC_IR, 'libelle': 'Prêt B1', 'capital': '2000,00',
                                                  'id_bien': B1, 'preteur': 'Banque test'})
    assert rep.status_code == 302
    id_emprunt = rep.headers['Location'].rsplit('/', 1)[-1]
    tableau = '\n'.join(('Date\tCapital amorti\tIntérêts\tCapital restant dû', '20/01/2026\t1 000,00\t47,31\t1 000,00',
                         '20/02/2026\t1 000,00\t29,13\t0,00'))
    assert app_test.post(f'/emprunts/{id_emprunt}/tableau', data={'collage': tableau}).status_code == 302
    _entete, lignes = _csv(app_test, SOC_IR, 2026)
    ecart = [l for l in lignes if l['type_operation'] == 'interets_emprunt_tableau']
    assert len(ecart) == 1 and ecart[0]['montant_centimes'] == '0' and ecart[0]['sens'] == 'information'
    assert ecart[0][ENTETE_DEDUCTIBLE] == str(7644 - 123456)
    assert '2072 ligne 3' in ecart[0]['ligne_fiscale']
    s = get_synthese_2072(SOC_IR, 2026)['lignes']
    assert s['3']['montant'] == 7644
    assert _somme_deductible(lignes) == sum(s[k]['montant'] for k in ('2a', '2b', '2c', '2d', '2g', '3')) == TOTAL_IR + 7644

def _excel(filtres):
    import openpyxl
    from services.export_excel_service import generer_export_excel_global
    buf, _nom = generer_export_excel_global(filtres)
    return openpyxl.load_workbook(io.BytesIO(buf.getvalue()))

def _lignes_feuille(ws):
    rows = list(ws.iter_rows(values_only=True))
    return rows[0], [dict(zip(rows[0], r)) for r in rows[1:]]

def test_excel_feuille_depenses_montants_deductibles_et_lignes_fiscales(base_ir):
    wb = _excel({'id_societe': SOC_IR})
    assert 'Dépenses' in wb.sheetnames and 'Paiements' in wb.sheetnames
    entete, lignes = _lignes_feuille(wb['Dépenses'])
    assert list(entete[:3]) == ['Origine', 'Date', 'Société']
    corps = [l for l in lignes if l['Origine'] in ('Dépense', 'Travail')]
    par_id = {l['ID']: l for l in corps}

    assert set(par_id) == DEP_2026 | {'K2-D9', 'K2-D10'} | {f'K2-T{i}' for i in range(1, 7)}
    assert 'K2-D11' not in par_id
    taxe = par_id['K2-D2']
    assert (taxe['Montant (EUR)'], taxe['Part TEOM non déductible (EUR)'], taxe['Montant déductible (EUR)']) == \
        (1200.0, 150.0, 1050.0)
    assert '2072 ligne 2a' in taxe['Ligne fiscale'] and taxe['Rapproché'] == 'Oui' and taxe['N° de pièce'] == 'FAC-K2-D2'
    assert taxe['Fournisseur'] == 'Fournisseur K2-D2' and taxe['Bien'] == 'Adresse K2-B1'
    assert par_id['K2-D6']['Ligne fiscale'] == 'à classer (non déduit)' and par_id['K2-D6']['Montant déductible (EUR)'] == 0
    assert par_id['K2-D5']['Récupérable'] == 'Oui' and par_id['K2-D5']['Montant déductible (EUR)'] == 0
    t1 = par_id['K2-T1']
    assert t1['Origine'] == 'Travail' and t1['Date'] == '2026-10-20' and t1['Montant déductible (EUR)'] == 1500.0
    assert par_id['K2-T3']['Montant déductible (EUR)'] == 0 and 'sans date de paiement' in par_id['K2-T3']['Ligne fiscale']

def test_excel_les_euros_sont_exacts_au_centime(base_ir):
    """Documentation retirée de la version publique."""
    wb = _excel({'id_societe': SOC_IR, 'date_debut': '2026-01-01', 'date_fin': '2026-12-31'})
    _entete, lignes = _lignes_feuille(wb['Dépenses'])
    corps = [l for l in lignes if l['Origine'] in ('Dépense', 'Travail')]
    assert {l['ID'] for l in corps} == DEP_2026 | {'K2-T1', 'K2-T3', 'K2-T4', 'K2-T5'}
    assert next(l for l in corps if l['ID'] == 'K2-D1')['Montant (EUR)'] == 333.33
    total_centimes = sum(round(l['Montant déductible (EUR)'] * 100) for l in corps)
    assert total_centimes == TOTAL_IR
    total = [l for l in lignes if l['Origine'] is None and l['Montant déductible (EUR)'] is not None]
    assert len(total) == 1 and round(total[0]['Montant déductible (EUR)'] * 100) == TOTAL_IR

def test_excel_filtre_societe_et_bien(base_ir, base_is):
    wb = _excel({'id_societe': SOC_IS})
    _e, lignes = _lignes_feuille(wb['Dépenses'])
    assert {l['ID'] for l in lignes if l['Origine'] in ('Dépense', 'Travail')} == \
        {f'K2-I{i}' for i in range(1, 7)} | {f'K2-TI{i}' for i in range(1, 6)}

    deduits = {l['ID']: l['Montant déductible (EUR)'] for l in lignes if l['Origine'] == 'Travail'}
    assert deduits == {'K2-TI1': 900.0, 'K2-TI2': 120.0, 'K2-TI3': 210.0, 'K2-TI4': 0, 'K2-TI5': 0}
    wb = _excel({'id_societe': SOC_IR, 'id_bien': B2})
    _e, lignes = _lignes_feuille(wb['Dépenses'])
    assert [l['ID'] for l in lignes if l['Origine'] in ('Dépense', 'Travail')] == ['K2-D3']

def _flux_avec_paiements(db, id_flux, soc, bien, loc, mois, details, rapproche):
    _inserer(db, 'locataires', id_locataire=loc, identite_complete='Locataire ' + loc, id_bien_affecte=bien,
             date_entree_bail='2024-01-01', statut_locataire='Actif', loyer_hc_bail=70000, archive=0)
    _inserer(db, 'flux_financiers', id_transaction=id_flux, mois_facturation=mois, id_locataire=loc,
             loyer_hc_appele=100000, charges_appelees=0, total_appele=100000,
             total_encaisse_reel=sum(d[1] for d in details), archive=0, rapproche=rapproche)
    for date, montant, mode, ref in details:
        _inserer(db, 'flux_paiements_details', id_transaction=id_flux, date_paiement=date, montant_paye=montant,
                 mode_paiement=mode, reference_paiement=ref)

def test_excel_feuille_paiements(base_ir, base_is):
    _flux_avec_paiements(base_ir, 'K2-F1', SOC_IR, B1, 'K2-L1', '2026-02',
                         [('2026-02-03', 33333, 'virement', 'VIR-1'), ('2026-03-04', 66667, 'cheque', 'CH-2')], 1)
    _flux_avec_paiements(base_ir, 'K2-F2', SOC_IR, B2, 'K2-L2', '2026-05', [('2026-05-06', 50000, 'virement', 'VIR-3')], 0)
    _flux_avec_paiements(base_is, 'K2-F3', SOC_IS, BI, 'K2-L3', '2026-04', [('2026-04-07', 99999, 'virement', 'VIR-4')], 1)
    wb = _excel({'id_societe': SOC_IR})
    entete, lignes = _lignes_feuille(wb['Paiements'])
    assert list(entete) == ['Date paiement', 'Locataire', 'Bien', 'Société', 'Mois du loyer', 'Montant (EUR)',
                            'Mode', 'Référence', 'Rapproché', 'ID transaction']
    assert [(l['Date paiement'], l['Montant (EUR)'], l['Rapproché']) for l in lignes] == \
        [('2026-02-03', 333.33, 'Oui'), ('2026-03-04', 666.67, 'Oui'), ('2026-05-06', 500.0, 'Non')]
    assert lignes[0]['Locataire'] == 'Locataire K2-L1' and lignes[0]['Bien'] == 'Adresse K2-B1'
    assert lignes[0]['Mois du loyer'] == '2026-02' and lignes[0]['Mode'] == 'virement' and lignes[0]['Référence'] == 'VIR-1'
    assert round(sum(l['Montant (EUR)'] for l in lignes) * 100) == 33333 + 66667 + 50000

    assert 'K2-F3' not in [l['ID transaction'] for l in lignes]
    _e, toutes = _lignes_feuille(_excel({})['Paiements'])
    assert {l['ID transaction'] for l in toutes} == {'K2-F1', 'K2-F2', 'K2-F3'}

    _e, fev = _lignes_feuille(_excel({'id_societe': SOC_IR, 'date_debut': '2026-03-04', 'date_fin': '2026-03-04'})['Paiements'])
    assert [l['Montant (EUR)'] for l in fev] == [666.67]

def test_excel_lire_avant_utilisation_ne_dit_plus_que_les_depenses_manquent(base_ir):
    wb = _excel({'id_societe': SOC_IR})
    texte = ' '.join(str(c.value) for c in wb['Lire avant utilisation']['A'] if c.value)
    assert 'ne figurent pas' not in texte and 'Depenses' in texte and 'Paiements' in texte

@pytest.fixture
def uploads(tmp_path, monkeypatch):
    from db import core as dbcore
    from db import documents as dbdocs
    from routes import documents as rd
    racine = tmp_path / 'uploads'
    (racine / 'pieces' / '2026').mkdir(parents=True)
    for module in (dbcore, dbdocs, rd):
        monkeypatch.setattr(module, 'UPLOAD_DIR', str(racine), raising=False)
    (tmp_path / 'secret.txt').write_text('hors zone')
    return racine

def _piece(db, uploads, id_doc, type_entite, id_entite, nom, contenu=b'PDF', **plus):
    if contenu is not None:
        (uploads / 'pieces' / '2026' / f'{id_doc}-{nom}').write_bytes(contenu)
    champs = dict(id_document=id_doc, type_entite=type_entite, id_entite=id_entite, type_document='Pièce justificative',
                  nom_fichier=nom, statut='Valide', chemin_fichier=f'pieces/2026/{id_doc}-{nom}', nom_affiche=nom,
                  archive=0, date_indexation='2026-10-01')
    champs.update(plus)
    cols = {r[1] for r in _sql(db, 'PRAGMA table_info(documents)')}
    _inserer(db, 'documents', **{k: v for k, v in champs.items() if k in cols})

def _zip_du_bien(app_test, id_bien):
    import app as application
    from services.export_dossier import generer_export_dossier_bien
    with application.app.test_request_context():
        contenu, _nom = generer_export_dossier_bien(id_bien)
    return zipfile.ZipFile(io.BytesIO(contenu))

def test_zip_contient_les_pieces_des_depenses_et_des_travaux_du_bien(app_test, base_ir, uploads, tmp_path):
    _piece(base_ir, uploads, 'PJ-D2', 'depense', 'K2-D2', 'taxe.pdf', b'TAXE')
    _piece(base_ir, uploads, 'PJ-D2B', 'depense', 'K2-D2', 'taxe.pdf', b'TAXE-BIS')
    _piece(base_ir, uploads, 'PJ-D3', 'depense', 'K2-D3', 'plombier.pdf', b'AUTRE-BIEN')
    _piece(base_ir, uploads, 'PJ-D4A', 'depense', 'K2-D4', 'ancienne.pdf', b'ARCHIVEE', archive=1)
    _piece(base_ir, uploads, 'PJ-D11', 'depense', 'K2-D11', 'dep-archivee.pdf', b'DEP-ARCHIVEE')
    _piece(base_ir, uploads, 'PJ-T1', 'travaux', 'K2-T1', 'devis.pdf', b'DEVIS')
    _piece(base_ir, uploads, 'PJ-LB', 'ligne_bancaire', 'K2-LS1', 'releve.pdf', b'RELEVE')
    _piece(base_ir, uploads, 'PJ-HZ', 'depense', 'K2-D1', 'secret.txt', None,
           chemin_fichier=str(tmp_path / 'secret.txt'), chemin_fichier_absolu=str(tmp_path / 'secret.txt'))
    zf = _zip_du_bien(app_test, B1)
    noms = zf.namelist()
    depenses = sorted(n for n in noms if n.startswith('Depenses/') and not n.endswith('.csv'))
    assert depenses == ['Depenses/K2-D2_PJ-D2-taxe.pdf', 'Depenses/K2-D2_PJ-D2B-taxe.pdf',
                        'Depenses/K2-D2_PJ-LB-releve.pdf', 'Depenses/Travaux_K2-T1_PJ-T1-devis.pdf']
    assert zf.read('Depenses/K2-D2_PJ-D2-taxe.pdf') == b'TAXE' and zf.read('Depenses/Travaux_K2-T1_PJ-T1-devis.pdf') == b'DEVIS'

    assert not any(b in zf.read(n) for n in depenses for b in (b'AUTRE-BIEN', b'ARCHIVEE', b'DEP-ARCHIVEE', b'hors zone'))
    index = list(csv.DictReader(io.StringIO(zf.read('Depenses/index_pieces_depenses.csv').decode('utf-8-sig')), delimiter=';'))
    assert {l['id_document']: l['fichier_present_archive'] for l in index} == \
        {'PJ-D2': 'oui', 'PJ-D2B': 'oui', 'PJ-LB': 'oui', 'PJ-T1': 'oui', 'PJ-HZ': 'non'}
    hz = next(l for l in index if l['id_document'] == 'PJ-HZ')
    assert hz['chemin_dans_archive'] == '' and hz['id_operation'] == 'K2-D1' and hz['operation'] == 'depense'
    readme = zf.read('README.txt').decode('utf-8')
    assert 'PIECES DES DEPENSES ET DES TRAVAUX (5)' in readme and 'Dont fichiers physiques inclus (dossier Depenses/) : 4' in readme
    assert 'Depenses/' in readme.split('CONTENU DE')[1].split('COMPLETUDE')[0]

def test_zip_noms_identiques_ne_s_ecrasent_pas(app_test, base_ir, uploads):
    """Documentation retirée de la version publique."""
    from services import export_dossier
    _piece(base_ir, uploads, 'PJ-A', 'depense', 'K2-D1', 'facture.pdf', b'UN')
    _piece(base_ir, uploads, 'PJ-B', 'depense', 'K2-D8', 'facture.pdf', b'DEUX')
    zf = _zip_du_bien(app_test, B1)
    contenus = sorted(zf.read(n) for n in zf.namelist() if n.startswith('Depenses/') and n.endswith('.pdf'))
    assert contenus == [b'DEUX', b'UN']

    noms = set()
    assert export_dossier._nom_unique_dans_archive(noms, 'K2-D1_x.pdf') == 'K2-D1_x.pdf'
    assert export_dossier._nom_unique_dans_archive(noms, 'K2-D1_x.pdf') == 'K2-D1_x_1.pdf'

def test_zip_sans_piece_dit_qu_il_n_y_en_a_pas(app_test, base_ir, uploads):
    zf = _zip_du_bien(app_test, B1)
    assert [n for n in zf.namelist() if n.startswith('Depenses/') and not n.endswith('.csv')] == []
    assert 'Depenses/index_pieces_depenses.csv' in zf.namelist()
    assert 'Aucune piece jointe aux depenses ni aux travaux de ce bien.' in zf.read('README.txt').decode('utf-8')

def test_zip_une_collecte_en_echec_n_est_pas_muette(app_test, base_ir, uploads, monkeypatch):
    from services import export_dossier

    def casse(_id_bien):
        raise RuntimeError('base illisible')
    monkeypatch.setattr(export_dossier, '_collecter_pieces_depenses_bien', casse)
    zf = _zip_du_bien(app_test, B1)
    readme = zf.read('README.txt').decode('utf-8')
    assert "Ce dossier est INCOMPLET" in readme
    assert 'README.txt' in zf.namelist() and not [n for n in zf.namelist() if n.startswith('Depenses/')]

def test_zip_la_liste_blanche_et_le_recalage_restent_ceux_des_documents(app_test, base_ir, uploads, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    from routes import documents as rd
    base = tmp_path / 'Projet' / 'Application_Gestion_Locative'
    (base / 'uploads' / 'pieces').mkdir(parents=True)
    (base / 'uploads' / 'pieces' / 'ancienne.pdf').write_bytes(b'ANCIENNE')
    monkeypatch.setattr(rd, 'BASE_DIR', str(base))
    monkeypatch.setattr(rd, 'UPLOAD_DIR', str(base / 'uploads'))
    ancien = 'C:\\Profils\\exemple\\Gestion locative (ancien)\\Application_Gestion_Locative\\uploads\\pieces\\ancienne.pdf'
    _piece(base_ir, uploads, 'PJ-OLD', 'depense', 'K2-D8', 'ancienne.pdf', None, chemin_fichier='',
           chemin_fichier_absolu=ancien)
    _piece(base_ir, uploads, 'PJ-OUT', 'depense', 'K2-D8', 'win.ini', None, chemin_fichier='',
           chemin_fichier_absolu='C:\\Windows\\win.ini')
    zf = _zip_du_bien(app_test, B1)
    assert zf.read('Depenses/K2-D8_ancienne.pdf') == b'ANCIENNE'
    assert not [n for n in zf.namelist() if 'win.ini' in n]

def _exercices(db, soc):
    return _sql(db, "SELECT id_exercice, date_debut, date_fin, statut FROM exercices_comptables "
                    "WHERE id_societe = ? ORDER BY date_debut", (soc,))

def test_exercice_cree_suit_la_cloture_des_statuts(db_test):
    """Documentation retirée de la version publique."""
    from services.comptes_exercices import initialiser_socle_2026_entite
    _societe(db_test, 'K2-LS', 'IS', cloture='30/06')
    _societe(db_test, 'K2-CIV', 'IR', cloture='31/12')
    _societe(db_test, 'K2-FEV', 'IS', cloture='28/02')
    assert initialiser_socle_2026_entite('K2-LS')['exercice_cree'] is True
    initialiser_socle_2026_entite('K2-CIV')
    initialiser_socle_2026_entite('K2-FEV')
    assert _exercices(db_test, 'K2-LS') == [('SOCLE_2026_K2_LS_EX', '2025-07-01', '2026-06-30', 'a_verifier')]
    assert _exercices(db_test, 'K2-CIV') == [('SOCLE_2026_K2_CIV_EX', '2026-01-01', '2026-12-31', 'a_verifier')]
    assert _exercices(db_test, 'K2-FEV') == [('SOCLE_2026_K2_FEV_EX', '2025-03-01', '2026-02-28', 'a_verifier')]

    assert initialiser_socle_2026_entite('K2-LS')['exercice_cree'] is False
    assert len(_exercices(db_test, 'K2-LS')) == 1

def test_exercice_cree_sans_cloture_lisible_refuse_tous_regimes(db_test):
    from services.comptes_exercices import initialiser_socle_2026_entite
    _societe(db_test, 'K2-VID', 'IR', cloture='')
    _societe(db_test, 'K2-ILL', 'IR', cloture='fin juin')
    initialiser_socle_2026_entite('K2-VID')
    initialiser_socle_2026_entite('K2-ILL')

    assert _exercices(db_test, 'K2-VID') == []
    assert _exercices(db_test, 'K2-ILL') == []

@pytest.mark.parametrize('debut, fin, accepte', [
    ('2025-07-01', '2026-06-30', True),
    ('2025-07-01', '2026-06-29', False),
    ('2025-07-01', '2026-07-01', False),
    ('2026-01-01', '2026-12-31', False),
    ('2024-03-15', '2025-06-30', True),
], ids=['cloture', 'veille', 'lendemain', 'annee_civile', 'premier_exercice_long'])
def test_valider_exercice_refuse_une_fin_contraire_aux_statuts(db_test, debut, fin, accepte):
    from services.comptes_exercices import valider_exercice_comptable
    _societe(db_test, 'K2-LS', 'IS', cloture='30/06')
    if accepte:
        assert valider_exercice_comptable('K2-LS', debut, fin, statut='ouvert') == []
    else:
        with pytest.raises(ValueError) as exc:
            valider_exercice_comptable('K2-LS', debut, fin, statut='ouvert')
        message = str(exc.value)
        assert '30/06' in message and 'statuts' in message and 'Rien n\'a été enregistré' in message
        assert fin[8:10] + '/' + fin[5:7] + '/' + fin[:4] in message

def test_valider_exercice_clos_est_refuse_comme_ouvert_mais_a_verifier_reste_permis(db_test):
    from services.comptes_exercices import valider_exercice_comptable
    _societe(db_test, 'K2-LS', 'IS', cloture='30/06')
    with pytest.raises(ValueError):
        valider_exercice_comptable('K2-LS', '2026-01-01', '2026-12-31', statut='clos')

    assert valider_exercice_comptable('K2-LS', '2026-01-01', '2026-12-31', statut='a_verifier') == []

def test_valider_exercice_bissextile_sur_une_cloture_au_28_fevrier(db_test):
    """Documentation retirée de la version publique."""
    from services.comptes_exercices import valider_exercice_comptable
    _societe(db_test, 'K2-FEV', 'IS', cloture='28/02')
    assert valider_exercice_comptable('K2-FEV', '2023-03-01', '2024-02-28', statut='ouvert') == []
    with pytest.raises(ValueError):
        valider_exercice_comptable('K2-FEV', '2023-03-01', '2024-02-29', statut='ouvert')

def test_valider_exercice_cloture_inconnue_ou_societe_inconnue_ne_refuse_pas(db_test):
    """Documentation retirée de la version publique."""
    from services.comptes_exercices import valider_exercice_comptable
    _societe(db_test, 'K2-VID', 'IR', cloture='')
    assert valider_exercice_comptable('K2-VID', '2026-04-01', '2027-03-31', statut='ouvert') == []
    assert valider_exercice_comptable('K2-FANTOME', '2026-04-01', '2027-03-31', statut='ouvert') == []

def test_modifier_exercice_refuse_sans_rien_ecrire(db_test):
    """Documentation retirée de la version publique."""
    from services.comptes_exercices import modifier_exercice_comptable
    _societe(db_test, 'K2-LS', 'IS', cloture='30/06')
    _inserer(db_test, 'exercices_comptables', id_exercice='K2-EX', id_societe='K2-LS', date_debut='2026-01-01',
             date_fin='2026-12-31', libelle='Exercice', statut='a_verifier', regime_fiscal='IS', archive=0)
    avant = _sql(db_test, 'SELECT * FROM exercices_comptables')
    with pytest.raises(ValueError, match='30/06'):
        modifier_exercice_comptable('K2-LS', 'K2-EX', '2026-01-01', '2026-12-31', 'ouvert', 'IS')
    assert _sql(db_test, 'SELECT * FROM exercices_comptables') == avant

    modifier_exercice_comptable('K2-LS', 'K2-EX', '2025-07-01', '2026-06-30', 'ouvert', 'IS')
    assert _exercices(db_test, 'K2-LS') == [('K2-EX', '2025-07-01', '2026-06-30', 'ouvert')]

def test_route_modifier_exercice_dit_le_refus_et_n_ecrit_rien(app_test, db_test):
    _societe(db_test, 'K2-LS', 'IS', cloture='30/06')
    _inserer(db_test, 'exercices_comptables', id_exercice='K2-EX', id_societe='K2-LS', date_debut='2026-01-01',
             date_fin='2026-12-31', libelle='Exercice', statut='a_verifier', regime_fiscal='IS', archive=0)
    avant = _sql(db_test, 'SELECT * FROM exercices_comptables')
    rep = app_test.post('/comptabilite/socle/K2-LS/exercice/K2-EX/modifier', follow_redirects=True, data={
        'date_debut': '2026-01-01', 'date_fin': '2026-12-31', 'statut': 'ouvert', 'regime_fiscal': 'IS'})
    corps = rep.get_data(as_text=True)
    assert rep.status_code == 200 and 'Exercice refusé' in corps and '30/06' in corps
    assert 'mis a jour' not in corps and 'Résultat à vérifier' not in corps
    assert _sql(db_test, 'SELECT * FROM exercices_comptables') == avant

    rep = app_test.post('/comptabilite/socle/K2-LS/exercice/K2-EX/modifier', follow_redirects=True, data={
        'date_debut': '2025-07-01', 'date_fin': '2026-06-30', 'statut': 'ouvert', 'regime_fiscal': 'IS'})
    assert 'Exercice K2-EX mis a jour' in rep.get_data(as_text=True)
    assert _exercices(db_test, 'K2-LS') == [('K2-EX', '2025-07-01', '2026-06-30', 'ouvert')]

def _ligne_releve(db, id_ligne, montant, sens):
    _inserer(db, 'releve_bancaire', id_ligne=id_ligne, id_societe='K2-SOC', date_operation='2026-05-10',
             libelle='Mouvement ' + id_ligne, montant=montant, sens=sens, id_compte='', id_exercice='', statut='Non rapproche')

def test_socle_un_debit_n_a_qu_un_signe_moins(app_test, db_test):
    _societe(db_test, 'K2-SOC', 'IR')
    _ligne_releve(db_test, 'K2-R1', -80000, 'debit')
    _ligne_releve(db_test, 'K2-R2', 45000, 'debit')
    _ligne_releve(db_test, 'K2-R3', 123456, 'credit')
    _ligne_releve(db_test, 'K2-R4', -18000, 'credit')
    corps = app_test.get('/comptabilite/socle?id_societe=K2-SOC').get_data(as_text=True)
    tableau = corps.split('data-testid="socle-lignes-releve"')[1].split('</table>')[0]

    def montant(id_ligne):
        """Documentation retirée de la version publique."""
        reste = tableau.split(f'small">{id_ligne}</div>')[1]
        return reste.split('text-end text-nowrap">')[1].split('</td>')[0].replace(chr(160), ' ').strip()
    assert montant('K2-R1') == '-800,00 €'
    assert montant('K2-R2') == '-450,00 €'
    assert montant('K2-R3') == '1 234,56 €'
    assert montant('K2-R4') == '-180,00 €'
    assert '--' not in tableau.replace('<!--', '').replace('-->', '')
