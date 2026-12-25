# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from db.fiscal.tva_echeance import (LIGNE_RETIREE_ILLISIBLE, TEXTE_BLOQUE_FORFAIT_TTC, TEXTE_TVA_ILLISIBLE, libelle_mois_tva)
from db.operations import MOTIF_ENVOI_DESACTIVE
from db.quittances_tva import TEXTE_SOCIETE_INTROUVABLE
from tests.test_tvaloy_l2a1_periode import LOC, SOC_F, _habitation_non_declaree, _semer_fictif
from tests.test_tvaloy_l2a2b_envoi import (LOC_B, MAIL_A, MAIL_B, _contact, _flashes, _ligne_du_preneur, _nb_communications,
                                           _semer_illisible, _semer_texte_b, courriel, sans_propagation)  # noqa: F401  (fixtures importées)

@pytest.fixture
def courriel_avis(courriel, monkeypatch):
    """Documentation retirée de la version publique."""
    import smtplib
    faux_l2a2b = smtplib.SMTP

    class FauxAvis(faux_l2a2b):
        def ehlo(self, *a):
            pass

        def sendmail(self, expediteur, destinataires, message):
            courriel.envoyes.append([destinataires] if isinstance(destinataires, str) else list(destinataires))
    monkeypatch.setattr(smtplib, 'SMTP', FauxAvis)
    return courriel

MOIS = "2026-01"

def _semer_illisible_et_habitation(db):

    c = sqlite3.connect(db)
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, numero_lot, taux_tva, "
              "type_activite_lmnp, archive) VALUES ('bien_l2b_b', ?, '2 rue Fictive, Ville', 30.0, 'Appartement', 'Vide', '4', 0, '', 0)", (SOC_F,))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, loyer_hc_bail, "
              "charges_bail, solde_ouverture, type_charges) VALUES (?, 'Preneur Habitation', 'bien_l2b_b', '2025-01-01', 'Actif', 50000, 5000, 0, "
              "'Provision')", (LOC_B,))

    c.execute("UPDATE locataires SET jour_limite_paiement = 5 WHERE id_locataire = ?", (LOC_B,))
    c.commit()
    c.close()
    _semer_illisible(db)
    _contact(db, LOC_B, MAIL_B)

def _ligne_avis(corps, nom):
    """Documentation retirée de la version publique."""
    lignes = [m.group(0) for m in re.finditer(r"<tr[^>]*>(?:(?!</tr>).)*?</tr>", corps, re.S) if nom in m.group(0)]
    assert len(lignes) == 1, (nom, len(lignes))
    return lignes[0]

def _poster_individuel(client, id_loc=LOC):
    return client.post(f"/avis/{id_loc}/email?mois={MOIS}", data={"mois": MOIS})

def test_texte_b_envoi_individuel_aucun_courriel(app_test, db_test, courriel):
    _semer_texte_b(db_test)
    r = _poster_individuel(app_test)
    assert r.status_code == 302 and r.headers['Location'].endswith(f"/avis/{LOC}?mois={MOIS}"), (r.status_code, r.headers.get('Location'))
    flashes = [html_lib.unescape(m) for m in _flashes(app_test)]
    assert flashes == [f"Erreur d'envoi : {TEXTE_BLOQUE_FORFAIT_TTC}"], flashes
    assert len(courriel.ouvertures) == 0 and courriel.envoyes == []
    assert _nb_communications(db_test) == 0

def test_texte_b_appel_direct_force_vrai_refuse(app_test, db_test, courriel):
    from routes.locatif.avis import envoyer_avis_email
    _semer_texte_b(db_test)
    res = envoyer_avis_email(LOC, MOIS, force=True)
    assert res['ok'] is False and res['erreur'] == TEXTE_BLOQUE_FORFAIT_TTC and res['ligne_retiree'] == TEXTE_BLOQUE_FORFAIT_TTC
    assert len(courriel.ouvertures) == 0 and _nb_communications(db_test) == 0

def test_societe_introuvable_envoi_individuel_refuse(app_test, db_test, courriel):
    from routes.locatif.avis import envoyer_avis_email
    _semer_fictif(db_test, {MOIS: (1000, 6124)})
    c = sqlite3.connect(db_test)
    c.execute("UPDATE societes SET nom_societe='' WHERE id_societe=?", (SOC_F,))
    c.commit()
    c.close()
    _contact(db_test)
    res = envoyer_avis_email(LOC, MOIS, force=True)
    assert res['ok'] is False and res['erreur'] == TEXTE_SOCIETE_INTROUVABLE
    assert len(courriel.ouvertures) == 0 and _nb_communications(db_test) == 0

def test_envoi_groupe_le_bloque_est_retire_l_autre_part(app_test, db_test, courriel_avis, sans_propagation):
    _semer_illisible_et_habitation(db_test)
    r = app_test.post("/avis/envoyer-mois", data={"mois": MOIS, "ids": [LOC, LOC_B]})
    assert r.status_code != 500, "TvaIllisible non attrapée à l'envoi groupé des avis : erreur 500"
    corps = html_lib.unescape(r.get_data(as_text=True))
    attendue = LIGNE_RETIREE_ILLISIBLE.format(mois=libelle_mois_tva(MOIS), identite="Preneur Fictif")
    assert r.status_code == 200 and attendue in corps and "61,24" not in corps
    assert len(courriel_avis.ouvertures) == 1 and courriel_avis.envoyes == [[MAIL_B]]
    assert _nb_communications(db_test) == 1

def test_envoi_groupe_liste_ligne_bloquee_sans_montant_case_desactivee(app_test, db_test, courriel, sans_propagation):
    _semer_illisible_et_habitation(db_test)
    r = app_test.get(f"/avis/envoyer-mois?mois={MOIS}")
    assert r.status_code == 200
    corps = r.get_data(as_text=True)
    bloquee = html_lib.unescape(_ligne_du_preneur(corps, "Preneur Fictif"))
    libre = html_lib.unescape(_ligne_du_preneur(corps, "Preneur Habitation"))
    attendue = LIGNE_RETIREE_ILLISIBLE.format(mois=libelle_mois_tva(MOIS), identite="Preneur Fictif")
    assert attendue in bloquee and "disabled" in bloquee and "61,24" not in bloquee
    assert attendue not in libre and "disabled" not in libre

def test_liste_avis_illisible_message_sans_montant_de_tva(app_test, db_test, courriel, sans_propagation):
    _semer_illisible(db_test)
    r = app_test.get(f"/avis?mois={MOIS}")
    assert r.status_code != 500, "TvaIllisible non attrapée dans la liste des avis : erreur 500"
    assert r.status_code == 200
    ligne = html_lib.unescape(_ligne_avis(r.get_data(as_text=True), "Preneur Fictif"))
    attendu = TEXTE_TVA_ILLISIBLE.format(mois=libelle_mois_tva(MOIS), identite="Preneur Fictif")
    assert attendu in ligne and "61,24" not in ligne and "ui-amount" not in ligne and "Document de la direction" not in ligne

def test_habitation_non_declaree_est_envoyee(app_test, db_test, courriel_avis):
    _habitation_non_declaree(db_test, "Vide")
    _contact(db_test)
    c = sqlite3.connect(db_test)
    c.execute("UPDATE locataires SET jour_limite_paiement = 5 WHERE id_locataire = ?", (LOC,))
    c.commit()
    c.close()
    r = _poster_individuel(app_test)
    assert r.status_code == 302
    assert len(courriel_avis.ouvertures) == 1 and courriel_avis.envoyes == [[MAIL_A]]
    assert all("TVA" not in m and "bloqué" not in m for m in _flashes(app_test))

@pytest.mark.parametrize("cas", ["habitation", "texte_b"])
def test_envoi_desactive_refus_actuel_inchange(app_test, db_test, courriel, cas):
    from database import set_parametre
    from routes.locatif.avis import envoyer_avis_email
    if cas == "habitation":
        _habitation_non_declaree(db_test, "Vide")
        _contact(db_test)
    else:
        _semer_texte_b(db_test)
    set_parametre('envoi_courriels_actif', '0')
    res = envoyer_avis_email(LOC, MOIS, force=True)
    assert res == {'ok': False, 'erreur': MOTIF_ENVOI_DESACTIVE}
    assert len(courriel.ouvertures) == 0
