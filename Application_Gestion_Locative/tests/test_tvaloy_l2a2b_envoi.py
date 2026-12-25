# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import datetime
import html as html_lib
import re
import smtplib
import sqlite3

import pytest

from db.fiscal.tva_echeance import LIGNE_RETIREE_ILLISIBLE, TEXTE_BLOQUE_FORFAIT_TTC, libelle_mois_tva
from db.loyers import ajouter_paiement_detail
from db.operations import MOTIF_ENVOI_DESACTIVE
from db.quittances_tva import TEXTE_SOCIETE_INTROUVABLE
from tests.test_tvaloy_l2a1_periode import LOC, SOC_F, _habitation_non_declaree, _semer_fictif

TX = f"Q-2026-01-{LOC}"
LOC_B = "loc_l2b_b"
TX_B = f"Q-2026-01-{LOC_B}"
MAIL_A, MAIL_B = "preneur@example.test", "habitation@example.test"

class _Envoi:
    """Documentation retirée de la version publique."""
    def __init__(self):
        self.ouvertures, self.envoyes = [], []

@pytest.fixture
def courriel(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from database import set_parametre
    set_parametre('smtp_host', 'smtp.example.test')
    set_parametre('smtp_user', 'bailleur@example.test')
    set_parametre('envoi_courriels_actif', '1')
    vu = _Envoi()

    class Faux:
        def __init__(self, *a, **k):
            vu.ouvertures.append(a)

        def __enter__(self):
            return self

        def __exit__(self, *e):
            return False

        def starttls(self):
            pass

        def login(self, *a):
            pass

        def sendmail(self, expediteur, destinataires, message):
            vu.envoyes.append(list(destinataires))
    monkeypatch.setattr(smtplib, 'SMTP', Faux)
    return vu

def _contact(db, loc=LOC, mail=MAIL_A):
    c = sqlite3.connect(db)
    c.execute("UPDATE locataires SET email_contact=?, consentement_email=1 WHERE id_locataire=?", (mail, loc))
    c.commit()
    c.close()

def _semer_texte_b(db):

    _semer_fictif(db, {"2026-01": (1000, 0)}, nature='ttc', forfait=True, loyer_appele=67361)
    _contact(db)

def _semer_illisible(db):

    _semer_fictif(db, {"2026-01": (1000, 6124)})
    c = sqlite3.connect(db)
    c.execute("DROP TRIGGER IF EXISTS trg_tva_flux_update")
    c.execute("UPDATE flux_financiers SET taux_tva_pdm=NULL WHERE id_locataire=? AND mois_facturation='2026-01'", (LOC,))
    c.commit()
    c.close()
    _contact(db)

def _semer_deux_preneurs(db):

    c = sqlite3.connect(db)
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, numero_lot, taux_tva, "
              "type_activite_lmnp, archive) VALUES ('bien_l2b_b', ?, '2 rue Fictive, Ville', 30.0, 'Appartement', 'Vide', '4', 0, '', 0)", (SOC_F,))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, loyer_hc_bail, "
              "charges_bail, solde_ouverture, type_charges) VALUES (?, 'Preneur Habitation', 'bien_l2b_b', '2025-01-01', 'Actif', 50000, 5000, 0, "
              "'Provision')", (LOC_B,))
    c.commit()
    c.close()
    _semer_texte_b(db)
    c = sqlite3.connect(db)
    total = c.execute("SELECT total_appele FROM flux_financiers WHERE id_locataire=? AND mois_facturation='2026-01'", (LOC_B,)).fetchone()[0]
    c.close()
    ajouter_paiement_detail(TX_B, "2026-01-15", total, "Virement", "REF-L2B", "", autoriser_trop_percu=True, autoriser_date_future=True)
    _contact(db, LOC_B, MAIL_B)

def _flashes(client):
    with client.session_transaction() as s:
        return [m for _, m in s.get('_flashes', [])]

def _nb_communications(db):
    c = sqlite3.connect(db)
    n = c.execute("SELECT COUNT(*) FROM communications").fetchone()[0]
    c.close()
    return n

def _ligne_du_preneur(corps, nom):
    """Documentation retirée de la version publique."""
    lignes = [m.group(0) for m in re.finditer(r"<tr[^>]*>(?:(?!</tr>).)*?</tr>", corps, re.S) if 'name="ids"' in m.group(0) and nom in m.group(0)]
    assert len(lignes) == 1, (nom, len(lignes))
    return lignes[0]

@pytest.fixture
def sans_propagation(monkeypatch):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    monkeypatch.setitem(flask_app_module.app.config, "PROPAGATE_EXCEPTIONS", False)

@pytest.fixture
def date_de_fevrier(monkeypatch):
    """Documentation retirée de la version publique."""
    class _Date(datetime.date):
        @classmethod
        def today(cls):
            return cls(2026, 2, 5)
    monkeypatch.setattr("routes.flux.date", _Date)

def test_texte_b_envoi_individuel_refuse_aucun_courriel(app_test, db_test, courriel):
    _semer_texte_b(db_test)
    r = app_test.post(f"/quittances/{TX}/envoyer", data={"geste": "envoyer"})
    assert r.status_code == 302
    assert _flashes(app_test) == [TEXTE_BLOQUE_FORFAIT_TTC]
    assert len(courriel.ouvertures) == 0 and courriel.envoyes == []
    assert _nb_communications(db_test) == 0

def test_texte_b_apercu_du_courriel_non_montre(app_test, db_test, courriel):
    _semer_texte_b(db_test)
    r = app_test.get(f"/quittances/{TX}/envoyer")
    corps = html_lib.unescape(r.get_data(as_text=True))
    assert r.status_code == 200 and TEXTE_BLOQUE_FORFAIT_TTC in corps
    assert "Veuillez trouver ci-dessous" not in corps and "€" not in corps.replace(TEXTE_BLOQUE_FORFAIT_TTC, "")
    assert len(courriel.ouvertures) == 0

def test_texte_b_force_vrai_meme_refus_aucun_courriel(app_test, db_test, courriel):

    from database import get_transaction
    from db.loyers import get_document_paiement_flux
    from helpers import envoyer_quittance_email
    _semer_texte_b(db_test)
    res = envoyer_quittance_email(TX, force=True)
    assert res['ok'] is False and res['erreur'] == TEXTE_BLOQUE_FORFAIT_TTC and res['refus_tva'] is True
    sans_tva = {k: v for k, v in get_document_paiement_flux(get_transaction(TX)).items() if k not in ('doc_tva', 'confrontation_tva')}
    res2 = envoyer_quittance_email(TX, force=True, document=sans_tva)
    assert res2['ok'] is False and res2['erreur'] == TEXTE_BLOQUE_FORFAIT_TTC
    assert len(courriel.ouvertures) == 0 and _nb_communications(db_test) == 0

def test_texte_b_envoi_groupe_le_bloque_est_retire_l_autre_part(app_test, db_test, courriel):
    _semer_deux_preneurs(db_test)
    r = app_test.post("/quittances/envoyer-mois", data={"mois": "2026-01", "ids": [TX, TX_B]})
    corps = html_lib.unescape(r.get_data(as_text=True))
    assert r.status_code == 200

    assert corps.count(TEXTE_BLOQUE_FORFAIT_TTC) == 3 and corps.index("Résultats de l'envoi") < corps.index(TEXTE_BLOQUE_FORFAIT_TTC)
    assert len(courriel.ouvertures) == 1 and courriel.envoyes == [[MAIL_B]]

def test_societe_introuvable_envoi_individuel_refuse(app_test, db_test, courriel):
    _semer_fictif(db_test, {"2026-01": (1000, 6124)})
    c = sqlite3.connect(db_test)
    c.execute("UPDATE societes SET nom_societe='' WHERE id_societe=?", (SOC_F,))
    c.commit()
    c.close()
    _contact(db_test)
    r = app_test.post(f"/quittances/{TX}/envoyer", data={"geste": "envoyer"})
    assert r.status_code == 302 and _flashes(app_test) == [TEXTE_SOCIETE_INTROUVABLE]
    assert len(courriel.ouvertures) == 0 and _nb_communications(db_test) == 0

def test_tva_illisible_dans_la_liste_message_sans_montant_jamais_500(app_test, db_test, courriel, sans_propagation, date_de_fevrier):
    _semer_illisible(db_test)
    r = app_test.get("/quittances")
    assert r.status_code != 500, "TvaIllisible non attrapée dans la liste : erreur 500"
    assert r.status_code == 200
    ligne = html_lib.unescape(_ligne_du_preneur(r.get_data(as_text=True), "Preneur Fictif"))
    assert "TVA illisible" in ligne and "janvier 2026" in ligne.lower() and "61,24" not in ligne

def test_tva_illisible_envoi_groupe_ligne_retiree_sans_montant(app_test, db_test, courriel, sans_propagation):
    _semer_illisible(db_test)
    r = app_test.post("/quittances/envoyer-mois", data={"mois": "2026-01", "ids": [TX]})
    assert r.status_code != 500, "TvaIllisible non attrapée à l'envoi groupé : erreur 500"
    corps = html_lib.unescape(r.get_data(as_text=True))
    attendue = LIGNE_RETIREE_ILLISIBLE.format(mois=libelle_mois_tva("2026-01"), identite="Preneur Fictif")
    assert r.status_code == 200 and attendue in corps and "61,24" not in corps
    assert len(courriel.ouvertures) == 0 and _nb_communications(db_test) == 0

def test_liste_ligne_bloquee_montre_son_message_sans_montant_de_tva(app_test, db_test, courriel, date_de_fevrier):
    _semer_texte_b(db_test)
    r = app_test.get("/quittances")
    ligne = html_lib.unescape(_ligne_du_preneur(r.get_data(as_text=True), "Preneur Fictif"))
    assert r.status_code == 200 and TEXTE_BLOQUE_FORFAIT_TTC in ligne
    assert "61,24" not in ligne and "TVA 10" not in ligne and "disabled" in ligne

def test_envoi_groupe_liste_ligne_bloquee_montre_son_message(app_test, db_test, courriel):
    _semer_deux_preneurs(db_test)
    r = app_test.get("/quittances/envoyer-mois?mois=2026-01")
    corps = r.get_data(as_text=True)
    bloquee = html_lib.unescape(_ligne_du_preneur(corps, "Preneur Fictif"))
    libre = html_lib.unescape(_ligne_du_preneur(corps, "Preneur Habitation"))
    assert r.status_code == 200 and TEXTE_BLOQUE_FORFAIT_TTC in bloquee and "disabled" in bloquee and "61,24" not in bloquee
    assert TEXTE_BLOQUE_FORFAIT_TTC not in libre and "disabled" not in libre

def test_habitation_nature_non_declaree_sans_tva_figee_est_envoyee(app_test, db_test, courriel):
    _habitation_non_declaree(db_test, "Vide")
    _contact(db_test)
    r = app_test.post(f"/quittances/{TX}/envoyer", data={"geste": "envoyer"})
    assert r.status_code == 302
    assert len(courriel.ouvertures) == 1 and courriel.envoyes == [[MAIL_A]]
    assert all("TVA" not in m and "bloqué" not in m for m in _flashes(app_test))
    corps = html_lib.unescape(app_test.get(f"/quittances/{TX}/envoyer").get_data(as_text=True))
    assert "Veuillez trouver ci-dessous" in corps and "Document bloqué" not in corps

@pytest.mark.parametrize("cas", ["habitation", "texte_b"])
def test_envoi_desactive_refus_actuel_inchange(app_test, db_test, courriel, cas):

    from database import set_parametre
    if cas == "habitation":
        _habitation_non_declaree(db_test, "Vide")
        _contact(db_test)
    else:
        _semer_texte_b(db_test)
    set_parametre('envoi_courriels_actif', '0')
    r = app_test.post(f"/quittances/{TX}/envoyer", data={"geste": "envoyer"})
    assert r.status_code == 302 and _flashes(app_test) == [MOTIF_ENVOI_DESACTIVE]
    assert len(courriel.ouvertures) == 0
