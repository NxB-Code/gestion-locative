# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import database
from db import core as db_core
from helpers import paginer, paginer_info

def _seed_flux(n=7):
    """Documentation retirée de la version publique."""
    db_core.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-12E', 'Societe 12E')"
    )
    db_core.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base) "
        "VALUES ('BIEN-12E', 'SOC-12E', '1 rue du Test, 99100 Villefictive', 50, 60000)"
    )
    db_core.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire) "
        "VALUES ('LOC-12E', 'Locataire Test 12E', 'BIEN-12E', 'Actif')"
    )
    for i in range(1, n + 1):
        statut = 'Soldé' if i % 2 else 'Impayé'
        encaisse = 50000 if i % 2 else 0

        db_core.execute(
            "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
            "loyer_hc_appele, total_appele, total_encaisse_reel, statut_paiement, archive, rapproche) "
            "VALUES (?, ?, 'LOC-12E', 50000, 50000, ?, ?, 0, 0)",
            (f"FLX-12E-{i:02d}", f"2026-{i:02d}", encaisse, statut),
        )

def test_get_flux_limit_offset(db_test):
    _seed_flux(7)
    page1 = database.get_flux(tri='mois_facturation', ordre='ASC', limit=3, offset=0)
    page2 = database.get_flux(tri='mois_facturation', ordre='ASC', limit=3, offset=3)
    fin = database.get_flux(tri='mois_facturation', ordre='ASC', limit=3, offset=6)
    assert [f['mois_facturation'] for f in page1] == ['2026-01', '2026-02', '2026-03']
    assert [f['mois_facturation'] for f in page2] == ['2026-04', '2026-05', '2026-06']
    assert [f['mois_facturation'] for f in fin] == ['2026-07']

def test_get_flux_sans_limit_compatibilite(db_test):
    _seed_flux(7)
    tous = database.get_flux()
    assert len(tous) == 7

def test_get_flux_synthese_agregats(db_test):
    _seed_flux(7)
    syn = database.get_flux_synthese()

    assert syn['nb_total'] == 7
    assert syn['total_appele'] == 7 * 50000
    assert syn['total_encaisse'] == 4 * 50000
    assert syn['nb_impayes'] == 3

    syn_impayes = database.get_flux_synthese(statut='Impayé')
    assert syn_impayes['nb_total'] == 3
    assert syn_impayes['nb_impayes'] == 3

    flux_all = database.get_flux()
    assert syn['total_appele'] == sum(f['total_appele'] or 0 for f in flux_all)
    assert syn['total_encaisse'] == sum(f['total_encaisse_reel'] or 0 for f in flux_all)
    assert syn['nb_impayes'] == sum(
        1 for f in flux_all if f['statut_paiement'] not in ('Soldé', 'Encaissé'))

def test_journal_audit_offset_recherche_et_compteur(db_test):
    for i in range(1, 6):
        database.enregistrer_action(
            'MODIFIER', 'locataire', f'LOC-{i}', f'Action numero {i}')
    assert database.compter_journal_audit() == 5
    assert database.compter_journal_audit(entite_type='locataire') == 5
    assert database.compter_journal_audit(entite_type='bien') == 0

    page = database.get_journal_audit(limite=2, offset=2)
    assert len(page) == 2
    tous = database.get_journal_audit(limite=100)
    assert [e['id_action'] for e in page] == [e['id_action'] for e in tous[2:4]]

    res = database.get_journal_audit(limite=100, recherche='numero 3')
    assert len(res) == 1 and res[0]['entite_id'] == 'LOC-3'
    assert database.compter_journal_audit(recherche='numero 3') == 1
    res_id = database.get_journal_audit(limite=100, recherche='LOC-4')
    assert len(res_id) == 1 and res_id[0]['entite_id'] == 'LOC-4'

def test_paginer_info_coherent_avec_paginer():
    items = list(range(60))
    attendu_items, attendu_info = paginer(items, 2, par_page=25)
    info = paginer_info(60, 2, par_page=25)
    assert info == attendu_info
    offset = (info['page'] - 1) * info['par_page']
    assert items[offset:offset + info['par_page']] == attendu_items

    assert paginer_info(0, 1, 25) == paginer([], 1, 25)[1]
    assert paginer_info(10, 99, 25) == paginer(list(range(10)), 99, 25)[1]
