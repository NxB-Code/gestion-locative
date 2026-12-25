# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""

import html
import sqlite3

import pytest

from db.gestionnaires import get_gestionnaire_actuel_du_bien
from db.rapprochement_regularisation import get_auto_fill_tiers_pour_bien
from db.syndics import get_syndic_actuel_du_bien
from routes.locatif._tiers_regularisation import _PHRASES_DETACHEMENT

ID_SOCIETE = "SCI-MANDAT-REPRISE"
ID_BIEN = "BIEN-MANDAT-REPRISE"
DATE_EXISTANTE = "2026-01-15"
DATE_NOUVELLE = "2026-07-01"

def _parametres(nature):
    if nature == "syndic":
        return {
            "table": "bien_syndics",
            "id_col": "id_syndic",
            "date_col": "date_debut",
            "fin_col": "date_fin",
            "tier_table": "syndics",
            "target": "SYN-MANDAT-CIBLE",
            "witness": "SYN-MANDAT-TEMOIN",
            "target_name": "Syndic Cible Reprise",
            "witness_name": "Syndic Témoin Reprise",
            "url_bien": f"/biens/{ID_BIEN}/syndics/lier",
            "url_detail": "/syndics/SYN-MANDAT-CIBLE",
            "retour": "syndic_detail",
            "form_date": "date_debut",
            "form_id": "id_syndic",
            "accordion": "accordion-syndic",
            "warning_testid": "avertissement-mandat-syndic",
            "selected_key": "id_syndic",
            "current": get_syndic_actuel_du_bien,
        }
    return {
        "table": "bien_gestionnaires",
        "id_col": "id_gestionnaire",
        "date_col": "date_debut_mandat",
        "fin_col": "date_fin_mandat",
        "tier_table": "gestionnaires",
        "target": "GES-MANDAT-CIBLE",
        "witness": "GES-MANDAT-TEMOIN",
        "target_name": "Gestionnaire Cible Reprise",
        "witness_name": "Gestionnaire Témoin Reprise",
        "url_bien": f"/biens/{ID_BIEN}/gestionnaires/lier",
        "url_detail": "/gestionnaires/GES-MANDAT-CIBLE",
        "retour": "gestionnaire_detail",
        "form_date": "date_debut_mandat",
        "form_id": "id_gestionnaire",
        "accordion": "accordion-gestionnaire",
        "warning_testid": "avertissement-mandat-gestionnaire",
        "selected_key": "id_gestionnaire",
        "current": get_gestionnaire_actuel_du_bien,
    }

def _seed(db_path, nature, origine):
    p = _parametres(nature)
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
        (ID_SOCIETE, "SCI Test Mandat Reprise"),
    )
    conn.execute(
        "INSERT INTO biens "
        "(id_bien, id_societe, adresse_complete, statut_bien, surface_m2) "
        "VALUES (?, ?, ?, 'Vacant', 50)",
        (ID_BIEN, ID_SOCIETE, "1 rue Fictive Mandat"),
    )
    for tier_id, name in (
        (p["target"], p["target_name"]),
        (p["witness"], p["witness_name"]),
    ):
        conn.execute(
            f"INSERT INTO {p['tier_table']} "
            f"({p['id_col']}, nom, statut, date_creation) "
            "VALUES (?, ?, 'Actif', '2026-01-01T00:00:00')",
            (tier_id, name),
        )

    if nature == "syndic":
        conn.execute(
            "INSERT INTO bien_syndics "
            "(id_bien,id_syndic,date_debut,date_fin,notes) VALUES (?,?,?,?,?)",
            (ID_BIEN, p["target"], DATE_EXISTANTE, "2026-03-31", "note historique cible"),
        )
        conn.execute(
            "INSERT INTO bien_syndics "
            "(id_bien,id_syndic,date_debut,date_fin,notes) VALUES (?,?,?,?,?)",
            (
                ID_BIEN,
                p["witness"],
                "2026-02-01",
                "" if origine == "fiche_tiers" else "2026-04-30",
                "note témoin",
            ),
        )
    else:
        conn.execute(
            "INSERT INTO bien_gestionnaires "
            "(id_bien,id_gestionnaire,date_debut_mandat,date_fin_mandat,type_mandat,notes) "
            "VALUES (?,?,?,?,?,?)",
            (
                ID_BIEN,
                p["target"],
                DATE_EXISTANTE,
                "2026-03-31",
                "recouvrement",
                "note historique cible",
            ),
        )
        conn.execute(
            "INSERT INTO bien_gestionnaires "
            "(id_bien,id_gestionnaire,date_debut_mandat,date_fin_mandat,type_mandat,notes) "
            "VALUES (?,?,?,?,?,?)",
            (
                ID_BIEN,
                p["witness"],
                "2026-02-01",
                "" if origine == "fiche_tiers" else "2026-04-30",
                "gestion_locative",
                "note témoin",
            ),
        )
    conn.commit()
    conn.close()
    return p

def _snapshot(db_path, table):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    result = [
        dict(row)
        for row in conn.execute(
            f"SELECT * FROM {table} WHERE id_bien=? ORDER BY 1,2,3",
            (ID_BIEN,),
        ).fetchall()
    ]
    conn.close()
    return result

def _payload(p, nature, date_debut):
    data = {
        p["form_id"]: p["target"],
        p["form_date"]: date_debut,
        "notes_mandat": "note nouvelle saisie",
    }
    if nature == "gestionnaire":
        data["type_mandat"] = "autre"
    return data

def _expected_collision_message(nature):
    tier = "syndic" if nature == "syndic" else "gestionnaire"
    return (
        f"Mandat non créé : un mandat existe déjà pour ce bien, ce {tier} "
        "et cette date de début. La ligne existante a été conservée. "
        "S'il s'agit d'un nouveau mandat, indiquez sa vraie nouvelle date "
        "de début. Rien n'a été enregistré."
    )

def _assert_warning_before_post(rendered, p, nature):
    rendered = html.unescape(rendered)
    assert f'data-testid="{p["warning_testid"]}"' in rendered
    assert (
        f"Un mandat existant pour ce bien, ce même {nature} et cette même date "
        "de début sera conservé"
    ) in rendered
    assert "il ne sera pas résilié automatiquement" in rendered
    assert "les deux mandats resteront ouverts" in rendered
    assert "La date de début la plus récente guide" in rendered
    assert "À dates égales, aucune priorité n'est définie" in rendered
    assert f"vérifiez le {nature} présélectionné" in rendered

@pytest.mark.parametrize("nature", ["syndic", "gestionnaire"])
@pytest.mark.parametrize("origine", ["fiche_bien", "fiche_tiers"])
def test_collision_exacte_refusee_sans_aucune_ecriture(
        app_test, db_test, nature, origine):
    """Documentation retirée de la version publique."""
    p = _seed(db_test, nature, origine)
    if origine == "fiche_bien":
        page = app_test.get(f"/biens/{ID_BIEN}/modifier")
        post_url = p["url_bien"]
        data = _payload(p, nature, DATE_EXISTANTE)
    else:
        page = app_test.get(p["url_detail"])
        post_url = p["url_bien"]
        data = _payload(p, nature, DATE_EXISTANTE)
        data["retour"] = p["retour"]

    assert page.status_code == 200
    rendered = page.get_data(as_text=True)
    _assert_warning_before_post(rendered, p, nature)
    if origine == "fiche_bien":
        assert p["url_bien"] in rendered
    else:
        assert f'value="{ID_BIEN}"' in rendered

    before = _snapshot(db_test, p["table"])
    response = app_test.post(post_url, data=data, follow_redirects=False)
    after = _snapshot(db_test, p["table"])

    assert response.status_code == 302
    assert after == before
    with app_test.session_transaction() as session:
        assert session.get("_flashes") == [
            ("danger", _expected_collision_message(nature))
        ]
    if origine == "fiche_bien":
        assert response.headers["Location"].endswith(
            f"/biens/{ID_BIEN}/modifier#{p['accordion']}"
        )
    else:
        assert response.headers["Location"].endswith(p["url_detail"])

@pytest.mark.parametrize("nature", ["syndic", "gestionnaire"])
def test_vraie_nouvelle_date_conserve_historique_et_tiers_temoins(
        app_test, db_test, nature):
    """Documentation retirée de la version publique."""
    p = _seed(db_test, nature, "fiche_tiers")
    before = _snapshot(db_test, p["table"])
    target_before = [row for row in before if row[p["id_col"]] == p["target"]]
    witness_before = [row for row in before if row[p["id_col"]] == p["witness"]]

    data = _payload(p, nature, DATE_NOUVELLE)
    data["retour"] = p["retour"]
    response = app_test.post(p["url_bien"], data=data, follow_redirects=False)
    after = _snapshot(db_test, p["table"])

    assert response.status_code == 302
    assert len(after) == len(before) + 1
    assert [row for row in after if row[p["id_col"]] == p["witness"]] == witness_before
    target_after = [row for row in after if row[p["id_col"]] == p["target"]]
    assert target_after[0] == target_before[0]
    assert {row[p["date_col"]] for row in target_after} == {
        DATE_EXISTANTE,
        DATE_NOUVELLE,
    }
    open_rows = [row for row in after if row[p["fin_col"]] == ""]
    assert {
        (row[p["id_col"]], row[p["date_col"]]) for row in open_rows
    } == {
        (p["witness"], "2026-02-01"),
        (p["target"], DATE_NOUVELLE),
    }

    current = p["current"](ID_BIEN)
    auto_fill = get_auto_fill_tiers_pour_bien(ID_BIEN)
    assert current[p["selected_key"]] == p["target"]
    assert auto_fill[p["selected_key"]] == p["target"]

@pytest.mark.parametrize("nature", ["syndic", "gestionnaire"])
def test_autre_tiers_meme_date_reste_autorise_sans_priorite_inventee(
        app_test, db_test, nature):
    """Documentation retirée de la version publique."""
    p = _seed(db_test, nature, "fiche_tiers")
    before = _snapshot(db_test, p["table"])
    witness_before = [row for row in before if row[p["id_col"]] == p["witness"]]

    data = _payload(p, nature, "2026-02-01")
    data["retour"] = p["retour"]
    response = app_test.post(p["url_bien"], data=data, follow_redirects=False)
    after = _snapshot(db_test, p["table"])

    assert response.status_code == 302
    assert len(after) == len(before) + 1
    assert [row for row in after if row[p["id_col"]] == p["witness"]] == witness_before
    open_rows_same_date = [
        row for row in after
        if row[p["fin_col"]] == "" and row[p["date_col"]] == "2026-02-01"
    ]
    assert {row[p["id_col"]] for row in open_rows_same_date} == {
        p["target"],
        p["witness"],
    }
    selected = p["current"](ID_BIEN)[p["selected_key"]]
    auto_fill = get_auto_fill_tiers_pour_bien(ID_BIEN)[p["selected_key"]]
    assert selected == auto_fill
    assert selected in {p["target"], p["witness"]}

def test_messages_mandat_clos_nomment_creation_reelle_et_nouvelle_date():
    for cause in ("mandat_clos", "absent_liste_et_mandat_clos"):
        message = _PHRASES_DETACHEMENT[cause]
        assert "rouvr" not in message.lower()
        assert "créez un nouveau mandat" in message
        assert "bouton « Mandater un bien »" in message
        assert "vraie nouvelle date de début" in message
