"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3

import pytest

def _semer_societe(conn, id_societe, regime_2026, assujetti, associe=True):
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, siren, regime_fiscal, regime_fiscal_2026, assujetti_tva, archive) "
        "VALUES (?, ?, ?, ?, ?, ?, 0)",
        (id_societe, "SCI " + id_societe, "999000052", "IS" if regime_2026 == "2065-IS" else "IR", regime_2026, assujetti))
    if associe:
        conn.execute(
            "INSERT INTO associes (id_associe, id_societe, nom_complet, qualite, nb_parts, pourcentage, statut) "
            "VALUES (?, ?, 'Saule Paul', 'Gérant associé', 100, 100.0, 'Actif')", ("ASS-" + id_societe, id_societe))

def _semer_bien(conn, id_bien, id_societe, usage="commercial", taux=0.0):
    conn.execute(
        "INSERT INTO biens (id_bien, id_societe, adresse_complete, usage_bien, taux_tva, valeur_achat, surface_m2, archive) "
        "VALUES (?, ?, ?, ?, ?, 35000000, 80.0, 0)", (id_bien, id_societe, "1 av " + id_bien, usage, taux))

def _semer_depense(conn, id_societe, id_bien):
    conn.execute(
        "INSERT INTO depenses (id_depense, id_societe, id_bien, date_depense, montant, categorie, recuperable, archive, part_teom) "
        "VALUES (?, ?, ?, '2026-03-15', 180000, 'Charges', 0, 0, NULL)", ("DEP-" + id_bien, id_societe, id_bien))

@pytest.fixture
def base(db_test):
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    yield conn
    conn.commit()
    conn.close()

def _prep(id_societe):
    from db.fiscal_preparation import get_preparation_fiscale
    d = get_preparation_fiscale(id_societe, annee=2026)
    assert d is not None
    return d

def _detail(d, code):
    return [x for x in d["details_manques"] if x["code"] == code]

def _nature(id_bien, id_societe, valeur):
    from db.tva_nature_loyer import ecrire_nature_loyer_tva
    ecrire_nature_loyer_tva(id_bien, id_societe, valeur)

MANQUE_1 = "1 bien(s) commercial(aux) sans taux_tva (SCI IS assujettie TVA)."

def test_c25_non_soumis_eteint_la_regle(base):
    _semer_societe(base, "SOC-IS8", "2065-IS", 1)
    _semer_bien(base, "BIEN-IS8", "SOC-IS8")
    _semer_depense(base, "SOC-IS8", "BIEN-IS8")
    base.commit()

    avant = _prep("SOC-IS8")
    sans_taux = _detail(avant, "tva_sans_taux")
    assert len(sans_taux) == 1 and sans_taux[0]["nombre"] == 1 and sans_taux[0]["id_bien"] == "BIEN-IS8"
    assert MANQUE_1 in avant["manques"]

    for nature in ("ht", "ttc"):
        _nature("BIEN-IS8", "SOC-IS8", nature)
        d = _prep("SOC-IS8")
        assert _detail(d, "tva_sans_taux")[0]["nombre"] == 1, nature
        assert MANQUE_1 in d["manques"], nature

    _nature("BIEN-IS8", "SOC-IS8", "non_soumis")
    apres = _prep("SOC-IS8")
    assert _detail(apres, "tva_sans_taux") == []
    assert MANQUE_1 not in apres["manques"]
    assert not any("taux_tva" in m for m in apres["manques"])

    assert _detail(apres, "tva_sans_bien_commercial") == []
    assert [x["code"] for x in apres["details_manques"]] == [x["code"] for x in avant["details_manques"] if x["code"] != "tva_sans_taux"]

def test_c26_seule_la_ligne_du_bien(base):
    _semer_societe(base, "SOC-IS8", "2065-IS", 1)
    _semer_societe(base, "SOC-AUTRE", "2065-IS", 1)
    _semer_bien(base, "BIEN-A", "SOC-IS8")
    _semer_bien(base, "BIEN-B", "SOC-IS8")
    _semer_bien(base, "BIEN-T", "SOC-IS8", taux=10.0)
    _semer_depense(base, "SOC-IS8", "BIEN-A")
    base.commit()

    _nature("BIEN-A", "SOC-IS8", "non_soumis")
    _nature("BIEN-T", "SOC-IS8", "non_soumis")
    d = _prep("SOC-IS8")
    ligne = _detail(d, "tva_sans_taux")
    assert len(ligne) == 1 and ligne[0]["nombre"] == 1 and ligne[0]["id_bien"] == "BIEN-B"

    from db.tva_nature_loyer import _cle
    base.execute("DELETE FROM parametres WHERE cle = ?", (_cle("BIEN-A"),))
    base.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, 'non_soumis', '')", (_cle("BIEN-A"),))
    base.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, 'non_soumis', 'SOC-AUTRE')",
                 (_cle("BIEN-A"),))
    base.commit()
    d2 = _prep("SOC-IS8")
    assert _detail(d2, "tva_sans_taux")[0]["nombre"] == 2

def test_c27_rien_d_autre_ne_bouge(base, monkeypatch):

    _semer_societe(base, "SOC-VIDE", "2065-IS", 1)
    _semer_bien(base, "BIEN-V", "SOC-VIDE", usage="habitation_nu")
    _semer_depense(base, "SOC-VIDE", "BIEN-V")

    _semer_societe(base, "SOC-IR8", "2072-IR", 0)
    _semer_bien(base, "BIEN-IR8", "SOC-IR8")
    _semer_depense(base, "SOC-IR8", "BIEN-IR8")

    _semer_societe(base, "SOC-IR9", "2072-IR", 1)
    _semer_bien(base, "BIEN-IR9", "SOC-IR9")
    _semer_depense(base, "SOC-IR9", "BIEN-IR9")
    _semer_societe(base, "SOC-NA", "2065-IS", 0)
    _semer_bien(base, "BIEN-NA", "SOC-NA")
    _semer_depense(base, "SOC-NA", "BIEN-NA")

    _semer_societe(base, "SOC-IS8", "2065-IS", 1)
    _semer_bien(base, "BIEN-IS8", "SOC-IS8")
    _semer_depense(base, "SOC-IS8", "BIEN-IS8")
    base.commit()

    d = _prep("SOC-VIDE")
    assert len(_detail(d, "tva_sans_bien_commercial")) == 1 and _detail(d, "tva_sans_taux") == []

    for sid, bid in (("SOC-IR8", "BIEN-IR8"), ("SOC-IR9", "BIEN-IR9"), ("SOC-NA", "BIEN-NA")):
        avant = _prep(sid)
        assert _detail(avant, "tva_sans_taux") == [], sid
        _nature(bid, sid, "non_soumis")
        apres = _prep(sid)
        assert apres["manques"] == avant["manques"] and apres["alertes"] == avant["alertes"]
        assert apres["details_manques"] == avant["details_manques"] and apres["statut"] == avant["statut"]
        assert _detail(apres, "tva_sans_taux") == []

    assert len(_detail(_prep("SOC-IS8"), "tva_sans_taux")) == 1
    import db.fiscal.tva_etat_bien as feuille
    monkeypatch.setattr(feuille, "etat_tva_bien", lambda *a, **k: (feuille.ETAT_HORS_CHAMP, None))
    assert _detail(_prep("SOC-IS8"), "tva_sans_taux") == []
