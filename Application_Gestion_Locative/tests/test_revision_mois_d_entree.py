"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

from db import indexation_garage as ig
from db.loyers import generer_flux_mensuels
from tests.test_v1_petits_jours import (LOC, _jours, _payer, _quittance, _semer, _sous_la_periode, _sql,  # noqa: F401
                                        pdf_saisi)

VU_LE = date(2027, 1, 15)

def _appele(db, ident):
    conn = sqlite3.connect(db)
    montants = conn.execute('SELECT loyer_hc_appele, charges_appelees FROM flux_financiers WHERE id_transaction = ?',
                            (ident,)).fetchone()
    conn.close()
    return montants

def _garde_sa_phrase(app_test, db, prises, ident, phrase, montants):
    assert _appele(db, ident) == montants
    assert _jours(ident) == phrase
    assert f'<div class="petit">{phrase}</div>' in _sous_la_periode(_quittance(app_test, prises, ident))

def test_logement_le_mois_d_entree_garde_sa_phrase_apres_la_revision_irl(app_test, db_test, pdf_saisi):  # noqa: F811
    _semer(db_test, entree='2026-03-12')
    generer_flux_mensuels('2026-03')
    ident = _payer(db_test, '2026-03')
    phrase, montants = 'du 12 au 31 mars : 20 jours sur 31', (40968, 12065)
    _garde_sa_phrase(app_test, db_test, pdf_saisi, ident, phrase, montants)
    _sql(db_test, "INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, indice) "
                  "VALUES (?, '2027-03-12', 63500, 64400, 'IRL')", (LOC,))
    _sql(db_test, 'UPDATE locataires SET loyer_hc_indexe = 64400 WHERE id_locataire = ?', (LOC,))
    _garde_sa_phrase(app_test, db_test, pdf_saisi, ident, phrase, montants)

def test_garage_loyer_et_forfait_revises_le_mois_d_entree_garde_sa_phrase(app_test, db_test, pdf_saisi):  # noqa: F811
    _semer(db_test, entree='2026-01-12', loyer=7500, charges=1350)
    _sql(db_test, "UPDATE biens SET type_lot = 'Parking'")
    _sql(db_test, "UPDATE locataires SET type_charges = 'Forfait', charges_actuelles = 1350")
    _sql(db_test, "DELETE FROM series_ilc_verifiees WHERE indice = 'ICC'")
    for annee, valeur in ((2024, '2000'), (2025, '2075'), (2026, '2050')):
        _sql(db_test, "INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, "
                      "verifie) VALUES ('ICC', 'T2', ?, ?, NULL, NULL, 'https://www.insee.fr/fictif', 1)",
             (annee, valeur))
    generer_flux_mensuels('2026-01')
    ident = _payer(db_test, '2026-01')
    phrase, montants = 'du 12 au 31 janvier : 20 jours sur 31', (4839, 871)
    _garde_sa_phrase(app_test, db_test, pdf_saisi, ident, phrase, montants)

    conn = sqlite3.connect(db_test)
    ig.enregistrer_clause(conn, LOC, {'loue_seul': '1', 'dans_batiment': '1', 'indice': 'ICC',
                                      'trimestre_ecrit': '0', 'trimestre': 'T2',
                                      'base_annee': '2025', 'base_valeur': '2075', 'a_partir_du': '2026-01-01',
                                      'jour_indexation': '1', 'mois_indexation': '1', 'loyer_base': '75,00',
                                      'forfait_base': '13,50', 'forfait_revise': '1'}, aujourd_hui=VU_LE)
    ig.appliquer_garage(conn, LOC, ig.apercu_garage(conn, LOC, VU_LE)['empreinte'], VU_LE)
    conn.commit()
    assert conn.execute('SELECT loyer_hc_indexe, charges_actuelles FROM locataires WHERE id_locataire = ?',
                        (LOC,)).fetchone() == (7410, 1334)
    conn.close()
    _garde_sa_phrase(app_test, db_test, pdf_saisi, ident, phrase, montants)
