# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html as html_lib
import logging
import re
import sqlite3
from datetime import date

import pytest

from db.fiscal.tva_echeance import TEXTE_BLOQUE_FORFAIT_TTC, TEXTE_TVA_ILLISIBLE
from db.loyers import generer_flux_mensuels
from tests.test_tvaloy_l2a1_periode import LOC, SOC_F, renseigner_bail_regularise
from tests.test_tvaloy_l2a2b_envoi import (TX, _contact, _nb_communications, _semer_texte_b, courriel,  # noqa: F401
                                           sans_propagation)

DEBUT_ILLISIBLE = TEXTE_TVA_ILLISIBLE.split('{mois}')[0]
MONTANTS_DE_TVA = ("61,24", "612,37")

def _semer_impayes(db, figes=None, nature='ht', forfait=False, loyer_appele=61237, regime='Commercial 3-6-9', habitation=False,
                   illisible_premier_mois=False):
    """Documentation retirée de la version publique."""
    figes = figes or {"2026-01": (1000, 6124), "2026-02": (1000, 6124)}
    c = sqlite3.connect(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, assujetti_tva, archive) "
              "VALUES (?, 'SCI Fictive L2c', 'IS', 'SCI', 1, 0)", (SOC_F,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, numero_lot, taux_tva, "
              "type_activite_lmnp, archive) VALUES ('bien_l2a1', ?, '1 rue Fictive, Ville', 40.0, ?, ?, '3', ?, '', 0)",
              (SOC_F, 'Appartement' if habitation else 'Local commercial', regime, 0 if habitation else 10))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
              "loyer_hc_bail, charges_bail, solde_ouverture, type_charges) VALUES (?, 'Preneur Fictif', 'bien_l2a1', '2025-01-01', "
              "'Actif', 61237, 8000, 0, ?)", (LOC, 'Forfait' if forfait else 'Provision'))
    if nature is not None:
        c.execute("INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_nature_loyer:bien_l2a1', ?, ?)", (nature, SOC_F))
    c.commit()
    c.close()
    for mois in figes:
        generer_flux_mensuels(mois)
    c = sqlite3.connect(db)
    for mois, fige in figes.items():
        taux, tva = fige if fige else (None, 0)
        c.execute("UPDATE flux_financiers SET taux_tva_pdm=?, tva_appelee=?, loyer_hc_appele=?, total_appele=? "
                  "WHERE id_locataire=? AND mois_facturation=?", (taux, tva, loyer_appele, loyer_appele + tva + 8000, LOC, mois))
    if illisible_premier_mois:
        c.execute("DROP TRIGGER IF EXISTS trg_tva_flux_update")
        c.execute("UPDATE flux_financiers SET taux_tva_pdm=NULL WHERE id_locataire=? AND mois_facturation='2026-01'", (LOC,))
    c.commit()
    c.close()
    _contact(db)

def _annuler_les_mois_sans_loyer(db):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    annee, numero = 2026, 3
    while (mois := f'{annee:04d}-{numero:02d}') <= date.today().strftime('%Y-%m'):
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, archive) "
                  "VALUES (?, ?, ?, 1)", (f'ANNULE-{mois}', mois, LOC))
        annee, numero = annee + numero // 12, numero % 12 + 1
    c.commit()
    c.close()

def _corps(r):
    return html_lib.unescape(r.get_data(as_text=True))

def _petit_de_la_liste(corps, testid):
    m = re.search(r'<small class="text-(?:danger|warning)" data-testid="%s">(.*?)</small>' % testid, corps, re.S)
    assert m, f"aucune ligne {testid} dans la liste"
    return m.group(1)

def test_mois_figes_lisibles_relance_emise_aucun_message(app_test, db_test):
    _semer_impayes(db_test)
    renseigner_bail_regularise(db_test)
    r = app_test.get(f"/relances/{LOC}")
    assert r.status_code == 200
    corps = _corps(r)
    assert 'data-testid="relance-tva-bloquee"' not in corps and 'data-testid="relance-tva-signal"' not in corps
    assert DEBUT_ILLISIBLE not in corps
    assert app_test.get(f"/relances/{LOC}/pdf").status_code != 409

def test_mois_illisible_apercu_message_sans_montant_jamais_500(app_test, db_test, sans_propagation):
    _semer_impayes(db_test, illisible_premier_mois=True)
    r = app_test.get(f"/relances/{LOC}")
    assert r.status_code == 200
    corps = _corps(r)
    assert 'data-testid="relance-tva-bloquee"' in corps
    assert DEBUT_ILLISIBLE in corps
    assert not any(m in corps for m in MONTANTS_DE_TVA)

def test_mois_illisible_pdf_409_avant_tout_moteur(app_test, db_test, sans_propagation):
    _semer_impayes(db_test, illisible_premier_mois=True)
    r = app_test.get(f"/relances/{LOC}/pdf")
    assert r.status_code == 409
    corps = _corps(r)
    assert DEBUT_ILLISIBLE in corps
    assert not any(m in corps for m in MONTANTS_DE_TVA)

def test_mois_illisible_liste_message_sur_la_ligne_sans_montant(app_test, db_test, sans_propagation):
    _semer_impayes(db_test, illisible_premier_mois=True)
    r = app_test.get("/relances")
    assert r.status_code == 200
    ligne = _petit_de_la_liste(_corps(r), "relance-tva-bloquee")
    assert DEBUT_ILLISIBLE in ligne
    assert not any(m in ligne for m in MONTANTS_DE_TVA)

def test_texte_b_aucune_relance_apercu_et_pdf(app_test, db_test):
    _semer_impayes(db_test, {"2026-01": (1000, 0), "2026-02": (1000, 0)}, nature='ttc', forfait=True, loyer_appele=67361)
    r = app_test.get(f"/relances/{LOC}")
    assert r.status_code == 200
    assert TEXTE_BLOQUE_FORFAIT_TTC in _corps(r) and 'data-testid="relance-tva-bloquee"' in _corps(r)
    p = app_test.get(f"/relances/{LOC}/pdf")
    assert p.status_code == 409
    assert TEXTE_BLOQUE_FORFAIT_TTC in _corps(p)

def test_habitation_jamais_bloquee_temoin(app_test, db_test, sans_propagation):

    _semer_impayes(db_test, {"2026-01": None, "2026-02": None}, nature=None, regime='Vide', habitation=True)
    r = app_test.get(f"/relances/{LOC}")
    assert r.status_code == 200
    assert 'data-testid="relance-tva-bloquee"' not in _corps(r)
    assert app_test.get(f"/relances/{LOC}/pdf").status_code != 409
    assert 'data-testid="relance-tva-bloquee"' not in _corps(app_test.get("/relances"))

def test_relance_courriel_bloquee_aucun_envoi(app_test, db_test, courriel):
    _semer_impayes(db_test, illisible_premier_mois=True)
    r = app_test.post(f"/relances/{LOC}/email")
    assert r.status_code == 302 and r.headers['Location'].endswith(f"/relances/{LOC}")
    assert len(courriel.ouvertures) == 0 and courriel.envoyes == []
    assert _nb_communications(db_test) == 0

def _flashes(client):
    with client.session_transaction() as s:
        return [m for _, m in s.get('_flashes', [])]

def test_contentieux_cas_bloque_aucune_ouverture(app_test, db_test, sans_propagation):
    _semer_impayes(db_test, illisible_premier_mois=True)
    r = app_test.post(f"/contentieux/{LOC}/ouvrir")
    assert r.status_code == 302 and r.headers['Location'].endswith("/contentieux")
    messages = _flashes(app_test)
    assert len(messages) == 1 and DEBUT_ILLISIBLE in messages[0]
    assert not any(m in messages[0] for m in MONTANTS_DE_TVA)

def test_contentieux_cas_emis_dossier_ouvert(app_test, db_test, sans_propagation):
    _semer_impayes(db_test)
    r = app_test.post(f"/contentieux/{LOC}/ouvrir")
    assert r.status_code == 302 and r.headers['Location'].endswith(f"/contentieux/{LOC}")
    assert any(m.startswith("Dossier contentieux ouvert") for m in _flashes(app_test))

def _declencher(monkeypatch):
    import db.automatisation
    from routes.rapprochement import _declencher_automatisation_quittances
    monkeypatch.setattr(db.automatisation, "mode_automatisation", lambda *a, **k: 'automatique')
    return _declencher_automatisation_quittances({'details': [{'id_transaction': TX, 'passe': 'exact'}]}, SOC_F)

def test_envoi_automatique_refus_de_tva_journalise_compteur_zero(app_test, db_test, courriel, monkeypatch, caplog):
    _semer_texte_b(db_test)
    with caplog.at_level(logging.WARNING):
        resultat = _declencher(monkeypatch)
    assert resultat == {'tentes': 1, 'envoyes': 0}
    assert len(courriel.ouvertures) == 0 and courriel.envoyes == []
    lignes = [r.getMessage() for r in caplog.records if "refus de TVA" in r.getMessage()]
    assert lignes == [f"Automatisation quittance : refus de TVA sur le flux {TX}, aucun envoi : {TEXTE_BLOQUE_FORFAIT_TTC}"]

def test_envoi_automatique_envoi_desactive_temoin_refus_actuel_inchange(app_test, db_test, courriel, monkeypatch, caplog):
    from database import set_parametre
    _semer_texte_b(db_test)
    set_parametre('envoi_courriels_actif', '0')
    with caplog.at_level(logging.WARNING):
        resultat = _declencher(monkeypatch)
    assert resultat == {'tentes': 1, 'envoyes': 0}
    assert len(courriel.ouvertures) == 0 and courriel.envoyes == []
    assert [r for r in caplog.records if "refus de TVA" in r.getMessage()] == []
