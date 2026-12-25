"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from tests.test_doc1_s2b_bilan_sortie import DEPOT, LOC, moteur_pdf, sortie  # noqa: F401  (fixtures voisines)
from tests.test_doc1_s2c_detail_dg import _formulaire

MOTIF = "Porte à remplacer (devis)"
RENDUS = ("apercu", "pdf", "lettre", "lettre/pdf")
DETAIL = {"retenue_loyers": 10000, "retenue_degradations": 20000}

CAS = {
    "total_seul": (30000, {}, [30000]),
    "detail_seul": (0, DETAIL, [10000, 20000]),
    "egaux": (30000, DETAIL, [10000, 20000]),
    "total_superieur": (40000, DETAIL, [10000, 20000, 10000]),
}

def _texte(html):
    texte = html_lib.unescape(re.sub(r"<[^>]+>", " ", html)).replace("\xa0", " ").replace("\u202f", " ")
    return re.sub(r"\s+", " ", texte).strip()

def _centimes(texte):
    trouve = re.search(r"(\d[\d ]*),(\d{2}) ?€", texte)
    return int(trouve[1].replace(" ", "")) * 100 + int(trouve[2]) if trouve else None

def _decompte(page):
    """Documentation retirée de la version publique."""
    rangs = []
    for rang in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cellules = [_texte(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", rang, re.S)]
        if len(cellules) == 2:
            rangs.append(cellules)
    debut = next(i for i, (lib, _) in enumerate(rangs)
                 if lib.startswith(("Dépôt de garantie", "Montant DG initial")))
    fin = next(i for i, (lib, _) in enumerate(rangs)
               if lib.upper().startswith(("MONTANT À RESTITUER", "MONTANT NET À VOUS RESTITUER")))
    retenues = [(lib, _centimes(montant)) for lib, montant in rangs[debut + 1:fin]]
    return _centimes(rangs[debut][1]), retenues, _centimes(rangs[fin][1])

def _rendre(client, moteur_pdf, rendu):
    avant = len(moteur_pdf)
    reponse = client.get(f"/dg/{LOC}/{rendu}")
    assert reponse.status_code == 200, (rendu, reponse.status_code)
    if not rendu.endswith("pdf"):
        return reponse.get_data(as_text=True)
    assert reponse.mimetype == "application/pdf" and len(moteur_pdf) == avant + 1
    return moteur_pdf[-1]

def _poser(db, total, detail, motif=MOTIF):
    colonnes = dict(id_restitution="R-CHASSE", id_locataire=LOC, date_restitution="2026-04-20",
                    depot_initial=DEPOT, montant_dg=DEPOT, deductions=total, motif_deductions=motif,
                    montant_restitue=DEPOT - (total or sum(detail.values())), statut="Restitué",
                    date_remise_cles="2026-03-31", **detail)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO restitutions_dg (" + ",".join(colonnes) + ") VALUES ("
                 + ",".join("?" * len(colonnes)) + ")", list(colonnes.values()))
    conn.commit()
    conn.close()
    return colonnes

@pytest.mark.parametrize("rendu", RENDUS)
@pytest.mark.parametrize("cas", list(CAS))
def test_depot_moins_retenues_imprimees_egale_le_montant_restitue(sortie, app_test, moteur_pdf, cas, rendu):
    total, detail, attendus = CAS[cas]
    pose = _poser(sortie, total, detail)
    depot, retenues, restitue = _decompte(_rendre(app_test, moteur_pdf, rendu))
    montants = [c for _, c in retenues if c is not None]
    assert depot == DEPOT and restitue == pose["montant_restitue"]
    assert montants == attendus
    assert depot - sum(montants) == restitue

    assert sum(MOTIF in lib for lib, _ in retenues) == (0 if rendu.startswith("lettre") else 1)
    assert any("Autres déductions" in lib for lib, _ in retenues) == (cas == "total_superieur")

@pytest.mark.parametrize("rendu", RENDUS)
def test_total_egal_au_detail_sans_motif_aucune_ligne_en_plus(sortie, app_test, moteur_pdf, rendu):
    _poser(sortie, 30000, DETAIL, motif="")
    _, retenues, _ = _decompte(_rendre(app_test, moteur_pdf, rendu))
    assert [c for _, c in retenues] == [10000, 20000]

@pytest.mark.parametrize("rendu", RENDUS)
def test_chaine_ecran_de_sortie_puis_page_du_depot_puis_documents(sortie, app_test, moteur_pdf, monkeypatch, rendu):
    monkeypatch.setattr("db.loyers.calculer_charges_reelles", lambda *_a, **_k: {"ecart": 0})
    sortie_ok = app_test.post(f"/locataires/{LOC}/sortie", data={
        "date_sortie": "2026-03-31", "dg_montant": "800.00", "dg_loyers": "100", "dg_degradations": "150",
        "dg_nettoyage": "50", "dg_autres": "25", "statut_dg": "Restitué", "remise_cles": "2026-03-31",
        "date_restitution": "2026-04-20", "notes_edl": "RAS", "motif_sortie": "Fin de bail",
        "exception_edl_sortie": "on", "exception_edl_note": "EDL papier signé.",
        "jeton_restitution": "jeton-sortie-chasse",
    })
    assert sortie_ok.status_code in (302, 303), sortie_ok.status_code
    envoi = app_test.post(f"/dg/{LOC}", data=_formulaire(app_test))
    assert envoi.status_code in (302, 303), envoi.status_code
    conn = sqlite3.connect(sortie)
    ecrit = conn.execute("SELECT deductions, montant_restitue FROM restitutions_dg WHERE id_locataire = ? "
                         "ORDER BY rowid DESC LIMIT 1", (LOC,)).fetchone()
    conn.close()
    assert ecrit == (32500, DEPOT - 32500)
    depot, retenues, restitue = _decompte(_rendre(app_test, moteur_pdf, rendu))
    montants = [c for _, c in retenues if c is not None]
    assert montants == [10000, 15000, 5000, 2500]
    assert depot == DEPOT and restitue == DEPOT - 32500 and depot - sum(montants) == restitue

@pytest.mark.parametrize("cas", list(CAS))
def test_meme_total_retenu_que_le_bilan_de_sortie(sortie, monkeypatch, cas):
    from db.depot_garantie import LIBELLES_DECOMPTE, lignes_de_retenue
    from db.operations import calculer_solde_tout_compte
    monkeypatch.setattr("db.loyers.calculer_charges_reelles", lambda *_a, **_k: {"ecart": 0})
    total, detail, _ = CAS[cas]
    pose = _poser(sortie, total, detail)
    retenu = sum(c or 0 for _, c, _ in lignes_de_retenue(pose, LIBELLES_DECOMPTE))
    bilan = calculer_solde_tout_compte(LOC, "2026-03-31")["retenues_dg"]
    assert retenu == bilan["total_retenues"]
    assert DEPOT - retenu == bilan["montant_restitue"]

def test_montant_illisible_jamais_imprime_comme_zero():
    from db.depot_garantie import LIBELLES_DECOMPTE, lignes_de_retenue
    assert lignes_de_retenue(None, LIBELLES_DECOMPTE) == []
    with pytest.raises(ValueError):
        lignes_de_retenue({"deductions": "abc"}, LIBELLES_DECOMPTE)

BILANS = ("sortie/bilan", "sortie/bilan/pdf")

def _bilan(client, moteur_pdf, rendu):
    avant = len(moteur_pdf)
    reponse = client.get(f"/locataires/{LOC}/{rendu}")
    assert reponse.status_code == 200, (rendu, reponse.status_code)
    if not rendu.endswith("pdf"):
        return reponse.get_data(as_text=True)
    assert len(moteur_pdf) == avant + 1
    return moteur_pdf[-1]

@pytest.mark.parametrize("rendu", BILANS)
@pytest.mark.parametrize("cas", list(CAS))
def test_bilan_depot_moins_retenues_imprimees_egale_le_montant_restitue(sortie, app_test, moteur_pdf, cas, rendu):
    total, detail, attendus = CAS[cas]
    pose = _poser(sortie, total, detail)
    depot, retenues, restitue = _decompte(_bilan(app_test, moteur_pdf, rendu))
    montants = [c for _, c in retenues if c is not None]
    assert depot == DEPOT and restitue == pose["montant_restitue"]
    assert montants == attendus
    assert depot - sum(montants) == restitue
    assert sum(MOTIF in lib for lib, _ in retenues) == 1
    assert any("Autres déductions" in lib for lib, _ in retenues) == (cas == "total_superieur")

def _messages(client):
    with client.session_transaction() as session:
        return " | ".join(str(m) for _, m in session.pop("_flashes", []))

def test_bilan_montant_illisible_dit_et_jamais_zero(sortie, app_test, moteur_pdf):
    _poser(sortie, 30000, {})
    conn = sqlite3.connect(sortie)
    conn.execute("UPDATE restitutions_dg SET deductions = 'abc' WHERE id_locataire = ?", (LOC,))
    conn.commit()
    conn.close()
    _, retenues, _ = _decompte(_bilan(app_test, moteur_pdf, "sortie/bilan"))
    assert [c for _, c in retenues] == [None]
    assert "illisibles" in retenues[0][0]
    reponse = app_test.get(f"/locataires/{LOC}/sortie/bilan/pdf")
    assert reponse.status_code == 302 and reponse.location.endswith(f"/locataires/{LOC}/sortie/bilan")
    assert moteur_pdf == [] and "le PDF n'est pas produit" in _messages(app_test)

@pytest.mark.parametrize("rendu", ("sortie",) + BILANS)
def test_solde_refuse_la_raison_est_dite_et_aucun_pdf(sortie, app_test, moteur_pdf, monkeypatch, rendu):
    from services.refus_metier import RefusMetier

    def refuser(*_a, **_k):
        raise RefusMetier("Le loyer de ce bail est illisible. Corrigez-le.")
    monkeypatch.setattr("routes.locataires.calculer_solde_tout_compte", refuser)
    page = app_test.get(f"/locataires/{LOC}/{rendu}", follow_redirects=True)
    assert page.status_code == 200 and page.mimetype == "text/html" and moteur_pdf == []
    assert "Le loyer de ce bail est illisible. Corrigez-le." in _texte(page.get_data(as_text=True))
