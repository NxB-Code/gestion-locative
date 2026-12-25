# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import io
import sqlite3
from datetime import date, timedelta

import pytest

from db.alertes import get_alertes_attestation_assurance
from tests.test_arborescence_modifications_g import form

SAISIE = "2026-03-05"
AVEC_DATE = ("Attestation d'assurance ajoutée à la date de la fiche : 05/03/2026. Si la nouvelle est plus récente, "
             "corrigez « Date de l'attestation ».")
SANS_DATE = "Attestation d'assurance ajoutée sans date. Écrivez « Date de l'attestation » : sans elle, l'alerte reste."
PIECE = b"%PDF-1.4\n% attestation fictive\n%%EOF"

@pytest.fixture(autouse=True)
def parc(db_test, monkeypatch, tmp_path):
    import helpers
    import routes.locataires as route
    monkeypatch.setattr(route, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(helpers, "UPLOAD_DIR", str(tmp_path / "uploads"))
    with sqlite3.connect(db_test) as c:
        c.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                  "VALUES ('SOC-A', 'SCI Fictive A', 'SCI', 'IR', 0)")
        c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, "
                  "dpe_classe, loyer_hc_base, charges_base, archive) "
                  "VALUES ('BIEN-A', 'SOC-A', '1 rue Fictive', 50.0, 'Appartement', 'Vide', 'C', 80000, 8000, 0)")

def _sql(db, requete, params=()):
    with sqlite3.connect(db) as c:
        return c.execute(requete, params).fetchall()

def _flashs(client):
    with client.session_transaction() as s:
        return [texte for _, texte in s.pop("_flashes", [])]

def _piece(nom="attestation.pdf"):
    return io.BytesIO(PIECE), nom

def _creer(client, **champs):
    donnees = dict(id_locataire="LOC-A", identite_complete="Preneur Fictif", id_bien_affecte="BIEN-A",
                   date_entree_bail="2026-01-01", date_expiration_bail="2028-12-31", loyer_hc_bail="800",
                   charges_bail="80", nb_mois_dg="1", statut_locataire="Actif", periodicite_paiement="Mensuelle",
                   jour_paiement="5", type_charges="Provision")
    donnees.update(champs)
    reponse = client.post("/locataires/ajouter", data=donnees)
    assert reponse.status_code == 302, _flashs(client)
    return reponse

def _modifier(client, **champs):
    page = client.get("/locataires/LOC-A/modifier")
    assert page.status_code == 200
    donnees = form(page.get_data(as_text=True), "email_contact")["data"]
    donnees.update(champs)
    reponse = client.post("/locataires/LOC-A/modifier", data=donnees)
    assert reponse.status_code == 302, _flashs(client)
    return reponse

def _emissions(db, categorie="attestation_assurance_locataire"):
    return [ligne[0] for ligne in _sql(db, "SELECT date_emission FROM documents WHERE type_document = ?", (categorie,))]

def _date_fiche(db):
    return _sql(db, "SELECT date_attestation_assurance FROM locataires WHERE id_locataire = 'LOC-A'")[0][0]

def _alerte(severite_attendue):
    trouvees = [a["severite"] for a in get_alertes_attestation_assurance() if a["id_locataire"] == "LOC-A"]
    assert trouvees == ([severite_attendue] if severite_attendue else []), trouvees

def test_a_la_creation_la_date_saisie_reste(app_test, db_test):
    _creer(app_test, date_attestation_assurance=SAISIE, doc_assurance=_piece())
    assert _emissions(db_test) == [SAISIE]
    assert _date_fiche(db_test) == SAISIE
    assert AVEC_DATE in _flashs(app_test)

def test_a_la_modification_la_date_saisie_reste(app_test, db_test):
    _creer(app_test)
    _flashs(app_test)
    _modifier(app_test, date_attestation_assurance=SAISIE, doc_assurance=_piece())
    assert _emissions(db_test) == [SAISIE]
    assert _date_fiche(db_test) == SAISIE
    assert _flashs(app_test).count(AVEC_DATE) == 1

def test_fiche_sans_date_aucune_date_devinee_l_alerte_reste(app_test, db_test):
    _creer(app_test, doc_assurance=_piece())
    assert [d or "" for d in _emissions(db_test)] == [""]
    assert not _date_fiche(db_test)
    assert SANS_DATE in _flashs(app_test)
    _alerte("critique")

def test_sans_attestation_jointe_aucun_message(app_test, db_test):
    _creer(app_test, date_attestation_assurance=SAISIE)
    assert not [t for t in _flashs(app_test) if "Attestation d'assurance ajoutée" in t]

def test_une_autre_categorie_garde_la_date_du_jour(app_test, db_test):
    _creer(app_test, date_attestation_assurance=SAISIE, doc_identification=_piece("identite.pdf"))
    dates = [ligne[0] for ligne in _sql(db_test, "SELECT date_emission FROM documents")]
    assert dates == [date.today().isoformat()]
    assert not [t for t in _flashs(app_test) if "Attestation d'assurance ajoutée" in t]

def _jour(ecart):
    return (date.today() - timedelta(days=ecart)).isoformat()

ANCIENNE, NOUVELLE = _jour(380), _jour(19)
SUIT = "La dernière attestation d'assurance jointe porte maintenant la date de la fiche"

def _pieces(db):
    return dict(_sql(db, "SELECT nom_fichier, COALESCE(date_emission, '') FROM documents"))

def _expirees():
    from db.alertes import get_documents_expirants
    return [d["nom_fichier"] for d in get_documents_expirants(60)]

def test_attestation_renouvelee_puis_date_corrigee_la_piece_suit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _creer(app_test, date_attestation_assurance=ANCIENNE, doc_assurance=_piece("vieille.pdf"))
    _sql(db_test, "UPDATE documents SET date_indexation = ?", (_jour(379) + "T10:00:00",))
    _modifier(app_test, doc_assurance=_piece("neuve.pdf"))
    assert _pieces(db_test) == {"vieille.pdf": ANCIENNE, "neuve.pdf": ANCIENNE} and "neuve.pdf" in _expirees()
    _flashs(app_test)
    _modifier(app_test, date_attestation_assurance=NOUVELLE)
    assert _pieces(db_test) == {"vieille.pdf": ANCIENNE, "neuve.pdf": NOUVELLE} and "neuve.pdf" not in _expirees()
    assert _date_fiche(db_test) == NOUVELLE and len([t for t in _flashs(app_test) if t.startswith(SUIT)]) == 1
    _alerte(None)

def test_piece_jointe_sans_date_puis_date_ecrite(app_test, db_test):
    _creer(app_test, doc_assurance=_piece())
    _modifier(app_test, date_attestation_assurance=NOUVELLE)
    assert _emissions(db_test) == [NOUVELLE]

def test_une_vieille_piece_n_est_jamais_rajeunie(app_test, db_test):
    """Documentation retirée de la version publique."""
    _creer(app_test, date_attestation_assurance=ANCIENNE, doc_assurance=_piece())
    _sql(db_test, "UPDATE documents SET date_indexation = ?", (_jour(379) + "T10:00:00",))
    _flashs(app_test)
    _modifier(app_test, date_attestation_assurance=NOUVELLE)
    assert _emissions(db_test) == [ANCIENNE] and not [t for t in _flashs(app_test) if t.startswith(SUIT)]

@pytest.mark.parametrize("geste", ["nouvelle_piece", "autre_date", "echeance_saisie", "archivee", "autre_locataire"])
def test_les_autres_pieces_gardent_leur_date(app_test, db_test, geste):
    _creer(app_test, date_attestation_assurance=ANCIENNE, doc_assurance=_piece("premiere.pdf"))
    attendue = ANCIENNE
    if geste == "autre_date":
        attendue = _jour(200)
        _sql(db_test, "UPDATE documents SET date_emission = ?", (attendue,))
    elif geste == "echeance_saisie":
        _sql(db_test, "UPDATE documents SET date_expiration = ?", (_jour(-30),))
    elif geste == "archivee":
        _sql(db_test, "UPDATE documents SET archive = 1")
    elif geste == "autre_locataire":
        _sql(db_test, "UPDATE document_locataires SET id_locataire = 'LOC-B'")
    jointe = {"doc_assurance": _piece("seconde.pdf")} if geste == "nouvelle_piece" else {}
    _modifier(app_test, date_attestation_assurance=NOUVELLE, **jointe)
    assert _pieces(db_test)["premiere.pdf"] == attendue
    assert _pieces(db_test).get("seconde.pdf", NOUVELLE) == NOUVELLE

def test_l_alerte_des_douze_mois_suit_la_date_saisie(app_test, db_test):
    ancienne = (date.today() - timedelta(days=500)).isoformat()
    _creer(app_test, date_attestation_assurance=ancienne, doc_assurance=_piece())
    assert _date_fiche(db_test) == ancienne and _emissions(db_test) == [ancienne]
    _alerte("avertissement")
