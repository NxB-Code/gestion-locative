"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from services import mention_decompte as M

ANNEE = 2028

def _plat(reponse):
    return html_lib.unescape(re.sub(r"\s+", " ", reponse.get_data(as_text=True)))

def _seed(db_path, suffixe, regime, nom, type_charges="Provision", mode_commercial="", annee=ANNEE):
    """Documentation retirée de la version publique."""
    id_loc, id_bien = f"LOC-D1C3-{suffixe}", f"BIEN-D1C3-{suffixe}"
    c = sqlite3.connect(db_path)
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, adresse_siege, archive) "
              "VALUES ('SOC-D1C3', 'SCI D1C3', '12 rue du Siège, 75001 Ville-Test', 0)")
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, regime_location, loyer_hc_base, charges_base, "
              "surface_m2, statut_bien, archive) VALUES (?, 'SOC-D1C3', '1 rue D1C3', ?, 70000, 6500, 45.0, 'Loué', 0)",
              (id_bien, regime))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, "
              "solde_report, charges_actuelles, type_charges, mode_charges_commercial) "
              "VALUES (?, ?, ?, ?, '', 'Actif', 70000, 6500, 70000, 70000, 0, 6500, ?, ?)",
              (id_loc, nom, id_bien, f"{annee}-01-01", type_charges, mode_commercial))
    for mois in range(1, 13):
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
                  "VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé')",
                  (f"TX-D1C3-{suffixe}-{mois:02d}", f"{annee}-{mois:02d}", id_loc))
    c.commit()
    c.close()
    return id_loc, id_bien

def _lignes(db_path, id_loc):
    c = sqlite3.connect(db_path)
    n = c.execute("SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?", (id_loc,)).fetchone()[0]
    c.close()
    return n

NOM_MOBILITE, NOM_VIDE = "Locataire MOBILITE D1C3", "Locataire VIDE D1C3"
NOM_COMMERCIAL, NOM_VIDE_CONTRACTUEL = "Locataire COMMERCIAL D1C3", "Locataire VIDE CONTRACTUEL D1C3"

def test_guide_ne_propose_que_les_baux_qui_admettent_une_regularisation(app_test, db_test):
    """Documentation retirée de la version publique."""
    vide, _ = _seed(db_test, "VID", "Vide", NOM_VIDE)
    absents = [
        (_seed(db_test, "MOB", "Mobilité", NOM_MOBILITE)[0], NOM_MOBILITE),
        (_seed(db_test, "COM", "Commercial 3-6-9", NOM_COMMERCIAL, mode_commercial="forfait_contractuel")[0], NOM_COMMERCIAL),
        (_seed(db_test, "VCO", "Vide", NOM_VIDE_CONTRACTUEL, mode_commercial="forfait_contractuel")[0], NOM_VIDE_CONTRACTUEL),
    ]
    reponse = app_test.get(f"/regularisation/guide?annee={ANNEE}")
    assert reponse.status_code == 200
    page = reponse.get_data(as_text=True)
    assert f'name="cr_{vide}"' in page and NOM_VIDE in page
    debut = page.index('Pas proposés cette année : ')
    phrase = page[debut:page.index('</p>', debut)]
    assert NOM_VIDE not in phrase.replace(NOM_VIDE_CONTRACTUEL, '')
    for id_loc, nom in absents:
        assert f'name="cr_{id_loc}"' not in page, nom
        assert f'{nom} (charges au forfait)' in phrase and page.count(nom) == 1, nom

def test_la_lecture_du_refus_precede_l_ouverture_de_l_ecriture_dans_la_sauvegarde_groupee():
    """Documentation retirée de la version publique."""
    import inspect
    from db.loyers import sauvegarder_regularisations_groupees
    source = inspect.getsource(sauvegarder_regularisations_groupees)
    assert "raison_sans_regularisation(" in source and "get_db_context(commit=True)" in source
    assert source.index("raison_sans_regularisation(") < source.index("get_db_context(commit=True)")

def _post_guide(app_test, ids):
    data = {"annee": str(ANNEE), "id_locataire": list(ids)}
    for i in ids:
        data.update({f"ca_{i}": "120000", f"cr_{i}": "900.00", f"statut_{i}": "A régulariser", f"notes_{i}": ""})
    return app_test.post("/regularisation/guide", data=data, follow_redirects=True)

def test_post_forge_du_guide_refuse_le_bail_mobilite_et_enregistre_le_jumeau(app_test, db_test):
    """Documentation retirée de la version publique."""
    mob, _ = _seed(db_test, "MOB", "Mobilité", NOM_MOBILITE)
    vide, _ = _seed(db_test, "VID", "Vide", NOM_VIDE)
    reponse = _post_guide(app_test, [mob, vide])
    assert reponse.status_code == 200
    assert _lignes(db_test, vide) == 1
    assert _lignes(db_test, mob) == 0
    page = _plat(reponse)
    assert "Lignes refusées à l'enregistrement" in page
    assert M.PHRASE_MOBILITE in page
    assert f"{NOM_MOBILITE} ({M.PHRASE_MOBILITE})" in page

def test_entree_refus_de_la_sauvegarde_groupee_porte_la_phrase_et_l_identite(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import sauvegarder_regularisations_groupees
    mob, _ = _seed(db_test, "MOB", "Mobilité", NOM_MOBILITE)
    crees, maj, traitees = sauvegarder_regularisations_groupees(
        ANNEE, [{"id_locataire": mob, "charges_reelles": 90000, "charges_appelees": 120000, "statut": "A régulariser"}])
    assert (crees, maj) == (0, 0)
    assert len(traitees) == 1
    entree = traitees[0]
    assert entree["refus"] == M.PHRASE_MOBILITE
    assert entree["cree"] is False
    assert entree["identite_complete"] == NOM_MOBILITE
    assert _lignes(db_test, mob) == 0

ECART_SEME = 5000

def _semer_regularisation(db_path, id_loc, ecart=ECART_SEME):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_path)
    c.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
              "ecart, statut) VALUES (?, ?, ?, 120000, ?, ?, 'A régulariser')",
              (f"REG-{ANNEE}-{id_loc}", ANNEE, id_loc, 120000 + ecart, ecart))
    c.execute("INSERT INTO regularisation_lignes (id_reg, ordre, poste, recuperable, montant_total_syndic, "
              "quote_part_locataire) VALUES (?, 0, 'eau_froide', 1, ?, ?)",
              (f"REG-{ANNEE}-{id_loc}", 120000 + ecart, 120000 + ecart))
    c.commit()
    c.close()

NOM_FORFAIT = "Locataire FORFAIT D1C3"

CAS_ISSUES = [

    pytest.param("MOB", "Mobilité", "Provision", "", NOM_MOBILITE, M.PHRASE_MOBILITE, "bien",
                 {"regime_location": "Vide"}, id="mobilite_regime_sur_la_fiche_du_bien"),
    pytest.param("MEU", "Meublé", "Forfait", "", "Locataire MEUBLE D1C3", M.PHRASE_MEUBLE_FORFAIT, "locataire",
                 {"type_charges": "Provision"}, id="meuble_forfait_type_de_charges_sur_la_fiche_du_locataire"),
    pytest.param("COM", "Commercial 3-6-9", "Provision", "forfait_contractuel", "Locataire COMMERCIAL D1C3",
                 M.PHRASE_COMMERCIAL_FORFAIT, "locataire", {"mode_charges_commercial": "provision_charges_reelles"},
                 id="commercial_mode_de_charges_sur_la_fiche_du_locataire"),
    pytest.param("FOR", "Vide", "Forfait", "", NOM_FORFAIT, f"Impossible : {NOM_FORFAIT} est au forfait de charges.",
                 "locataire", {"type_charges": "Provision"}, id="vide_au_forfait_type_de_charges_sur_la_fiche_du_locataire"),
]

def _liens_d_issue(page_brut):
    """Documentation retirée de la version publique."""
    return {ident: href for href, ident in re.findall(
        r'<a href="([^"]+)"\s+class="[^"]*"\s+id="(lien-fiche-(?:bien|locataire))"', page_brut)}

def _corriger_par_l_ecran(app_test, url, champ_cle, **corrections):
    """Documentation retirée de la version publique."""
    from tests.test_arborescence_formulaire_bien_g3 import FormesHTML5
    html = app_test.get(url).get_data(as_text=True)
    dom = FormesHTML5(html)
    principal = dom.owner(next(el for el in dom.root.iter("input") if el.get("name") == champ_cle))
    data = dom.data(principal)
    for el in dom.controles(principal):
        if (el.tag == "input" and el.get("type") == "date" and el.get("name") in data
                and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data[el.get("name")])):
            data[el.get("name")] = ""
    if champ_cle == "id_bien" and not data.get("adresse_complete") and not data.get("adresse_numero_rue"):
        data["adresse_numero_rue"] = "1 rue D1C3"
    data.update(corrections)
    return app_test.post(url, data=data, follow_redirects=False)

@pytest.mark.parametrize("suffixe,regime,type_charges,mode,nom,texte,ecran,correction", CAS_ISSUES)
def test_issue_du_refus_de_creation_on_suit_le_lien_on_corrige_le_refus_tombe(
        app_test, db_test, suffixe, regime, type_charges, mode, nom, texte, ecran, correction):
    id_loc, id_bien = _seed(db_test, suffixe, regime, nom, type_charges, mode)
    donnees = {"id_locataire": id_loc, "annee": str(ANNEE), "statut": "A régulariser",
               "charges_appelees": "100.00", "charges_reelles": "90.00"}
    refus = app_test.post("/regularisation/ajouter", data=donnees)
    assert refus.status_code == 200
    page = refus.get_data(as_text=True)
    assert texte in _plat(refus)
    assert _lignes(db_test, id_loc) == 0

    liens = _liens_d_issue(page)
    url_bien, url_locataire = f"/biens/{id_bien}/modifier", f"/locataires/{id_loc}/modifier"
    assert liens == ({"lien-fiche-bien": url_bien} if ecran == "bien" else {"lien-fiche-locataire": url_locataire})

    if ecran == "bien":
        envoi = _corriger_par_l_ecran(app_test, liens["lien-fiche-bien"], "id_bien", id_societe="SOC-D1C3", **correction)
    else:
        envoi = _corriger_par_l_ecran(app_test, liens["lien-fiche-locataire"], "id_locataire", **correction)
    assert envoi.status_code == 302, envoi.get_data(as_text=True)[:2000]
    apres = app_test.post("/regularisation/ajouter", data=donnees)
    assert apres.status_code in (200, 302, 303)
    assert "Pas de régularisation pour ce bail" not in _plat(apres) and "est au forfait de charges" not in _plat(apres)
    assert _lignes(db_test, id_loc) == 1

@pytest.mark.parametrize("suffixe,regime,type_charges,mode,nom,texte,ecran,correction", CAS_ISSUES[:3])
def test_notice_d_une_regularisation_existante_l_avertissement_tombe_quand_la_fiche_est_corrigee(
        app_test, db_test, suffixe, regime, type_charges, mode, nom, texte, ecran, correction):
    """Documentation retirée de la version publique."""
    id_loc, id_bien = _seed(db_test, suffixe, regime, nom, type_charges, mode)
    _semer_regularisation(db_test, id_loc, ecart=-5000)
    adresse = f"/regularisation/REG-{ANNEE}-{id_loc}/notice"
    avant = app_test.get(adresse)
    assert avant.status_code == 200 and "RÉGULARISATION DES CHARGES" in _plat(avant)
    assert "Cette régularisation est enregistrée, mais " in _plat(avant)
    assert "n'est pas produit" not in _plat(avant)
    url = f"/biens/{id_bien}/modifier" if ecran == "bien" else f"/locataires/{id_loc}/modifier"
    cle = "id_bien" if ecran == "bien" else "id_locataire"
    corrections = dict(correction, id_societe="SOC-D1C3") if ecran == "bien" else correction
    assert _corriger_par_l_ecran(app_test, url, cle, **corrections).status_code == 302
    apres = app_test.get(adresse)
    assert apres.status_code == 200 and "RÉGULARISATION DES CHARGES" in _plat(apres)
    assert "Cette régularisation est enregistrée, mais " not in _plat(apres)

def test_le_regime_ne_leve_pas_le_refus_du_meuble_au_forfait_donc_aucun_lien_vers_le_bien(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc, id_bien = _seed(db_test, "MEU", "Meublé", "Locataire MEUBLE D1C3", "Forfait")
    donnees = {"id_locataire": id_loc, "annee": str(ANNEE), "statut": "A régulariser",
               "charges_appelees": "100.00", "charges_reelles": "90.00"}
    assert M.PHRASE_MEUBLE_FORFAIT in _plat(app_test.post("/regularisation/ajouter", data=donnees))
    envoi = _corriger_par_l_ecran(app_test, f"/biens/{id_bien}/modifier", "id_bien", id_societe="SOC-D1C3",
                                  regime_location="Vide")
    assert envoi.status_code == 302
    apres = app_test.post("/regularisation/ajouter", data=donnees)
    assert "est au forfait de charges" in _plat(apres) and M.PHRASE_MEUBLE_FORFAIT not in _plat(apres)
    assert _lignes(db_test, id_loc) == 0

def test_issue_de_la_fonction_unique_suit_la_meme_decision_que_le_refus():
    """Documentation retirée de la version publique."""
    assert M.issue_sans_regularisation_du_locataire(None) is None
    assert M.regularisation_possible({"regime_location": "Vide", "type_charges": "Provision"}) == (True, None)
    for loc, ecrans in (
        ({"id_locataire": "L", "id_bien_affecte": "B", "regime_location": "Mobilité"}, ("bien",)),
        ({"id_locataire": "L", "id_bien_affecte": "B", "regime_location": "Meublé", "type_charges": "Forfait"},
         ("locataire",)),
        ({"id_locataire": "L", "id_bien_affecte": "B", "regime_location": "Commercial 3-6-9",
          "mode_charges_commercial": "forfait_contractuel"}, ("locataire",)),
        ({"id_locataire": "L", "id_bien_affecte": "B", "regime_location": "Vide", "type_charges": "Forfait"},
         ("locataire",)),
    ):
        assert M._decision(loc)[1] == ecrans
        assert M._decision(loc)[0] == M.regularisation_possible(loc)[1]
    assert M._decision({"regime_location": "Vide", "type_charges": "Provision"}) == (None, ())
