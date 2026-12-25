"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from pathlib import Path

import pytest

from services import mention_decompte as M

RACINE = Path(__file__).resolve().parents[1]
MOBILITE_TEXTE = ("Pas de régularisation pour ce bail : en bail mobilité, les charges sont un forfait versé avec le "
                  "loyer, sans régularisation (article 25-18 de la loi n° 89-462 du 6 juillet 1989). Si le régime est "
                  "faux, corrigez-le sur la fiche du bien.")
MEUBLE_TEXTE = ("Pas de régularisation pour ce bail : en location meublée au forfait, les charges sont un forfait "
                "versé avec le loyer, sans régularisation (article 25-10, 2°, de la loi n° 89-462 du 6 juillet 1989). "
                "Si c'est le type de charges qui est faux, corrigez-le sur la fiche du locataire.")
COMMERCIAL_TEXTE = ("Pas de régularisation pour ce bail : le bail commercial prévoit un forfait de charges, sans "
                    "régularisation. Si le mode de charges est faux, corrigez-le sur la fiche du locataire.")

def forfait_texte(nom, habitation=True):
    """Documentation retirée de la version publique."""
    debut = f"Impossible : {nom} est au forfait de charges. La régularisation ne s'applique qu'aux charges provisionnelles"
    if habitation:
        return f"{debut} (Art. 23 loi 89-462)."
    return f"{debut}. Si le type de charges est faux, corrigez-le sur la fiche du locataire."

AUTRE_REGIME_TEXTE = "Les charges de ce bail commercial sont forfaitaires et ne peuvent pas être régularisées."

def test_table_datee_dates_d_effet_et_sources():
    t = M.REGLES_DATEES
    assert t['forfait_mobilite']['effet'] == '2018-11-25' and 'LEGIARTI000037649100' in t['forfait_mobilite']['source']
    assert t['forfait_meuble']['effet'] == '2014-03-27' and 'LEGIARTI000028779195' in t['forfait_meuble']['source']
    assert t['commercial_l145_40_2']['effet'] == '2014-09-01'
    assert 'LEGIARTI000029103688' in t['commercial_l145_40_2']['source']
    assert t['commercial_r145_36']['effet'] == '2014-11-06'
    assert 'LEGIARTI000029704640' in t['commercial_r145_36']['source']
    assert M.date_effet_commercial() == '2014-11-06'

def test_les_phrases_affichees_lisent_la_table():
    assert M.PHRASE_MOBILITE == MOBILITE_TEXTE
    assert M.PHRASE_MEUBLE_FORFAIT == MEUBLE_TEXTE
    assert M.PHRASE_COMMERCIAL_FORFAIT == COMMERCIAL_TEXTE

    assert M.base_legale_mention('meuble') == ("articles 25-10, 1°, et 23 de la loi n° 89-462 du 6 juillet "
                                               "1989 (logement meublé loué avec provisions pour charges).")
    assert M.base_legale_mention('commercial') == "articles L. 145-40-2 et R. 145-36 du code de commerce."
    assert M.base_legale_mention('vide') == "Article 23 de la loi 89-462 du 6 juillet 1989."
    assert M.base_legale_mention(None) == ''

def test_le_libelle_base_legale_n_est_ecrit_dans_aucune_copie_de_la_table():
    """Documentation retirée de la version publique."""
    for famille in ('vide', 'meuble', 'commercial'):
        suite = M.base_legale_mention(famille)
        assert len(suite) > 20 and suite.endswith('.'), famille
        assert 'Base légale' not in suite and 'base légale' not in suite.lower(), famille
    for cle, regle in M.REGLES_DATEES.items():
        assert all('base légale' not in str(valeur).lower() for valeur in regle.values()), cle
    assert 'base légale :' not in (RACINE / 'services/mention_decompte.py').read_text(encoding='utf-8').lower()

_FICHIERS_BALAYES = {
    "templates/_mention_art23_decompte.html": "{% if mention_famille == 'commercial' %}",
    "templates/regularisation_decompte_locataire_pdf.html": "Décompte de charges locatives",
    "templates/regularisation_notice.html": 'id="avertissement-regularisation"',
    "templates/_liens_issue_sans_regularisation.html": 'id="liens-issue-sans-regularisation"',
    "routes/locatif/regularisations.py": "def regularisation_decompte_pdf",
}

@pytest.mark.parametrize("fichier", list(_FICHIERS_BALAYES))
def test_aucun_article_ni_date_de_la_table_ecrit_ailleurs(fichier):
    source = (RACINE / fichier).read_text(encoding="utf-8")
    assert source.strip()
    assert _FICHIERS_BALAYES[fichier] in source
    for fragment in ("145-40-2", "R. 145-36", "25-10", "25-18", "2014-11-06", "2018-11-25"):
        assert fragment not in source, (fichier, fragment)

@pytest.mark.parametrize("loc,attendu_ok,attendu_texte", [
    ({'regime_location': 'Mobilité', 'type_charges': 'Provision'}, False, MOBILITE_TEXTE),
    ({'regime_location': 'Mobilité', 'type_charges': 'Forfait'}, False, MOBILITE_TEXTE),
    ({'regime_location': 'Meublé', 'type_charges': 'Forfait'}, False, MEUBLE_TEXTE),
    ({'regime_location': 'Commercial 3-6-9', 'mode_charges_commercial': 'forfait_contractuel'}, False,
     COMMERCIAL_TEXTE),

    ({'identite_complete': 'Locataire D1S2A', 'regime_location': 'Vide', 'type_charges': 'Forfait'}, False,
     forfait_texte('Locataire D1S2A')),
    ({'identite_complete': 'Locataire D1S2A', 'regime_location': 'Précaire', 'type_charges': 'Forfait'}, False,
     forfait_texte('Locataire D1S2A', habitation=False)),
    ({'identite_complete': 'Locataire D1S2A', 'regime_location': 'Commercial 3-6-9', 'type_charges': 'Forfait'}, False,
     forfait_texte('Locataire D1S2A', habitation=False)),
    ({'regime_location': 'Vide', 'type_charges': 'Forfait'}, False, forfait_texte('Ce locataire')),
    ({'regime_location': 'Meublé', 'type_charges': 'Provision'}, True, None),
    ({'regime_location': 'Vide', 'type_charges': 'Provision'}, True, None),
    ({'regime_location': 'Vide', 'type_charges': ''}, True, None),
    ({'regime_location': 'Commercial 3-6-9', 'mode_charges_commercial': 'provisions'}, True, None),
])
def test_regularisation_possible_selon_le_regime_et_le_forfait(loc, attendu_ok, attendu_texte):
    assert M.regularisation_possible(loc) == (attendu_ok, attendu_texte)

def test_le_bail_prime_sur_le_bien_pour_la_regularisation():
    assert M.regularisation_possible({'regime_location': 'Vide', 'type_charges': 'Provision'},
                                     {'regime_location': 'Mobilité'}) == (False, MOBILITE_TEXTE)
    assert M.regularisation_possible({'regime_location': 'Mobilité'}, {'regime_location': ''}) == (False, MOBILITE_TEXTE)

def test_regime_d_habitation_avec_mode_de_charges_commercial_est_refuse_comme_avant_s2a():
    """Documentation retirée de la version publique."""
    mode = {'mode_charges_commercial': 'forfait_contractuel', 'type_charges': 'Provision'}
    assert M.regularisation_possible({**mode, 'regime_location': 'Commercial 3-6-9'}) == (False, COMMERCIAL_TEXTE)
    assert M.regularisation_possible({'regime_location': 'Commercial 3-6-9', 'type_charges': 'Provision'}) == (True, None)
    for regime in ('Vide', 'Meublé', 'Précaire', ''):
        assert M.regularisation_possible({**mode, 'regime_location': regime}) == (False, AUTRE_REGIME_TEXTE), regime

    assert M.regularisation_possible({**mode, 'regime_location': 'Commercial 3-6-9'},
                                     {'regime_location': 'Vide'}) == (False, AUTRE_REGIME_TEXTE)

    assert M.famille_mention_decompte({**mode, 'regime_location': 'Vide', 'type_lot': 'Appartement'}) == 'vide'

@pytest.mark.parametrize("loc,texte", [
    ({'identite_complete': 'Locataire D1S2A', 'regime_location': 'Vide', 'type_charges': 'Forfait'},
     forfait_texte('Locataire D1S2A')),
    ({'identite_complete': 'Locataire D1S2A', 'regime_location': 'Mixte', 'type_charges': 'Forfait'},
     forfait_texte('Locataire D1S2A')),
    ({'identite_complete': 'Locataire D1S2A', 'regime_location': '', 'type_charges': 'Forfait'},
     forfait_texte('Locataire D1S2A', habitation=False)),
    ({'regime_location': 'Précaire', 'mode_charges_commercial': 'forfait_contractuel'}, AUTRE_REGIME_TEXTE),
    ({'regime_location': 'Mixte', 'mode_charges_commercial': 'forfait_contractuel'}, AUTRE_REGIME_TEXTE),
])
def test_branches_reprises_de_04d9a06e_vide_mixte_inconnu_au_forfait_precaire_et_habitation_au_contractuel(loc, texte):
    """Documentation retirée de la version publique."""
    assert M.regularisation_possible(loc) == (False, texte)

def test_la_creation_ne_garde_aucun_blocage_de_repli_la_fonction_unique_decide_seule():
    """Documentation retirée de la version publique."""
    import inspect
    assert list(inspect.signature(M.raison_sans_regularisation).parameters) == ['id_locataire']
    corps = inspect.getsource(M.raison_sans_regularisation)
    assert 'regularisation_possible_du_locataire' in corps
    for lecture in ('type_charges', 'mode_charges_commercial', 'identite_complete'):
        assert lecture not in corps, lecture
    route = (RACINE / 'routes/locatif/regularisations.py').read_text(encoding='utf-8')
    route_statut = (RACINE / 'routes/locatif/regularisations_statut.py').read_text(encoding='utf-8')
    service = (RACINE / 'services/mention_decompte.py').read_text(encoding='utf-8')
    for fragment in ('forfaitaires et ne peuvent pas', 'est au forfait de charges'):
        assert fragment in service, fragment
        assert fragment not in route, fragment
        assert fragment not in route_statut, fragment
    assert 'raison_sans_regularisation(f.get' in route
    assert 'SELECT type_charges, mode_charges_commercial' not in route
    assert 'SELECT type_charges, mode_charges_commercial' not in route_statut

@pytest.mark.parametrize("type_lot,regime,attendu", [
    ("Appartement", "Vide", 'vide'),
    ("Parking", "Vide", None),
    ("Cave", "Vide", None),
    ("", "Vide", None),
    ("Appartement", "Meublé", 'meuble'),
    ("Parking", "Meublé", None),
    ("Studio", "Meublé", 'meuble'),
])
def test_mention_vide_et_meuble_seulement_pour_un_logement(type_lot, regime, attendu):
    assert M.famille_mention_decompte({'regime_location': regime, 'type_lot': type_lot,
                                       'type_charges': 'Provision'}) == attendu

@pytest.mark.parametrize("loc,attendu", [
    ({'regime_location': 'Vide', 'type_lot': 'Appartement', 'type_charges': 'Provision'}, 'vide'),
    ({'regime_location': 'Vide', 'type_lot': 'Appartement', 'type_charges': 'Forfait'}, 'vide'),
    ({'regime_location': 'Mixte', 'type_lot': 'Appartement', 'type_charges': 'Forfait'}, 'vide'),
    ({'regime_location': 'Mixte', 'type_lot': 'Appartement', 'type_charges': 'Provision'}, 'vide'),
    ({'regime_location': 'Meublé', 'type_lot': 'Appartement', 'type_charges': 'Forfait'}, 'meuble'),
    ({'regime_location': 'Mobilité', 'type_lot': 'Appartement', 'type_charges': 'Provision'}, None),
    ({'regime_location': 'Précaire', 'type_lot': 'Appartement', 'type_charges': 'Provision'}, None),
    ({'regime_location': 'Commercial 3-6-9', 'type_lot': 'Local commercial', 'type_charges': 'Forfait',
      'date_dernier_renouvellement': '2020-01-01'}, 'commercial'),
    ({'regime_location': 'Commercial 3-6-9', 'type_lot': 'Local commercial', 'type_charges': 'Provision',
      'date_dernier_renouvellement': '2020-01-01'}, 'commercial'),
])
def test_mention_suit_le_type_de_bail_et_non_le_type_de_charges(loc, attendu):
    assert M.famille_mention_decompte(loc) == attendu

@pytest.mark.parametrize("bail,renouvellement,attendu", [
    ({'date_signature': '2014-11-06'}, '', 'commercial'),
    ({'date_signature': '2014-11-05'}, '', None),
    ({'date_signature': '2010-03-01'}, '2014-11-05', None),
    ({'date_signature': '2010-03-01'}, '2014-11-06', 'commercial'),
    ({'date_signature': ''}, '', None),
    (None, '', None),
    ({'date_signature': '2020-01-01', 'reconstitue': True}, '', None),
    ({'date_signature': 'pas une date'}, '', None),
])
def test_mention_commercial_selon_la_date_connue_du_bail(bail, renouvellement, attendu):
    loc = {'regime_location': 'Commercial 3-6-9', 'type_lot': 'Local commercial', 'type_charges': 'Provision',
           'date_dernier_renouvellement': renouvellement}
    assert M.famille_mention_decompte(loc, bail) == attendu

@pytest.mark.parametrize("type_lot,regime,attendu", [
    ("Appartement", "Vide", True), ("Maison", "Meublé", True), ("Studio", "Vide", True),
    ("Parking", "Vide", False), ("Appartement", "Commercial 3-6-9", False), ("Appartement", "Précaire", False),
    ("Appartement", "", False), ("", "Vide", False),
])
def test_loi_89_s_applique_a_un_logement_d_habitation(type_lot, regime, attendu):
    assert M.loi_89_s_applique({'type_lot': type_lot, 'regime_location': regime}) is attendu

ID_LOC, ID_BIEN, ANNEE = "LOC-D1S2A-RONDE", "BIEN-D1S2A-RONDE", 2028

def _seed(db_path, regime, type_charges="Provision", mode_commercial=""):
    c = sqlite3.connect(db_path)
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-D1S2A-R', 'SCI D1S2A', 0)")
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, regime_location, loyer_hc_base, charges_base, "
              "surface_m2, statut_bien, archive) VALUES (?, 'SOC-D1S2A-R', '1 rue D1S2A', ?, 70000, 6000, 45.0, "
              "'Loué', 0)", (ID_BIEN, regime))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, "
              "solde_report, charges_actuelles, type_charges, mode_charges_commercial) "
              "VALUES (?, 'Locataire D1S2A', ?, ?, '', 'Actif', 70000, 6000, 70000, 70000, 0, 6000, ?, ?)",
              (ID_LOC, ID_BIEN, f"{ANNEE}-01-01", type_charges, mode_commercial))
    for mois in range(1, 13):
        c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
                  "VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé')", (f"TX-D1S2A-{mois:02d}", f"{ANNEE}-{mois:02d}", ID_LOC))
    c.commit()
    c.close()

def _creer(app_test):
    r = app_test.post("/regularisation/ajouter", data={
        'id_locataire': ID_LOC, 'annee': str(ANNEE), 'statut': 'A régulariser',
        'charges_appelees': '100.00', 'charges_reelles': '90.00'})
    return r

def _nb_regularisations(db_path):
    c = sqlite3.connect(db_path)
    n = c.execute("SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=?", (ID_LOC,)).fetchone()[0]
    c.close()
    return n

@pytest.mark.parametrize("regime,type_charges,mode,attendu", [
    ("Mobilité", "Provision", "", MOBILITE_TEXTE),
    ("Mobilité", "Forfait", "", MOBILITE_TEXTE),
    ("Meublé", "Forfait", "", MEUBLE_TEXTE),
    ("Commercial 3-6-9", "Provision", "forfait_contractuel", COMMERCIAL_TEXTE),
])
def test_creation_refusee_avec_le_texte_accorde(app_test, db_test, regime, type_charges, mode, attendu):
    _seed(db_test, regime, type_charges, mode)
    r = _creer(app_test)
    assert r.status_code == 200
    page = html_lib.unescape(re.sub(r"\s+", " ", r.get_data(as_text=True)))
    assert attendu in page
    assert _nb_regularisations(db_test) == 0

def test_creation_vide_a_provisions_n_est_pas_refusee_par_la_fonction(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test, "Vide", "Provision", "")
    r = _creer(app_test)
    assert "Pas de régularisation pour ce bail" not in html_lib.unescape(r.get_data(as_text=True))
    assert r.status_code in (200, 302, 303)
    assert _nb_regularisations(db_test) == 1

def test_creation_vide_au_forfait_refusee_par_la_fonction_unique(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test, "Vide", "Forfait", "")
    r = _creer(app_test)
    assert r.status_code == 200
    page = html_lib.unescape(re.sub(r"\s+", " ", r.get_data(as_text=True)))
    assert forfait_texte("Locataire D1S2A") in page
    assert "est au forfait de charges" in page
    assert _nb_regularisations(db_test) == 0

def test_creation_regime_d_habitation_avec_mode_commercial_est_refusee_comme_avant_s2a(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test, "Vide", "Provision", "forfait_contractuel")
    r = _creer(app_test)
    assert r.status_code == 200
    page = html_lib.unescape(re.sub(r"\s+", " ", r.get_data(as_text=True)))
    assert AUTRE_REGIME_TEXTE in page
    assert COMMERCIAL_TEXTE not in page
    assert _nb_regularisations(db_test) == 0

@pytest.mark.parametrize("regime,habitation", [
    ("Vide", True), ("Mixte", True),
    ("Commercial 3-6-9", False), ("Précaire", False), ("", False), ("Régime inconnu", False),
])
def test_l_article_23_n_est_cite_que_pour_une_location_d_habitation(regime, habitation):
    loc = {'identite_complete': 'Locataire D1S2A', 'regime_location': regime, 'type_charges': 'Forfait'}
    ok, texte = M.regularisation_possible(loc)
    assert ok is False
    assert texte == forfait_texte('Locataire D1S2A', habitation=habitation)
    citation = M.REGLES_DATEES['vide_art_23']['citation_courte']
    assert (citation in texte) is habitation
    assert ('89-462' in texte) is habitation
    assert ('corrigez-le sur la fiche du locataire' in texte) is (not habitation)

def test_la_citation_de_l_article_23_n_est_pas_ecrite_en_dur_dans_le_service():
    source = (RACINE / 'services/mention_decompte.py').read_text(encoding='utf-8')
    assert source.count('Art. 23 loi 89-462') == 1
    assert M.REGLES_DATEES['vide_art_23']['citation_courte'] == 'Art. 23 loi 89-462'

def test_commercial_au_forfait_on_suit_le_lien_on_corrige_le_type_de_charges_la_creation_passe(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.test_doc1_s2a_corr3 import _corriger_par_l_ecran, _liens_d_issue, _lignes, _plat
    from tests.test_doc1_s2a_corr3 import _seed as _seed_corr3
    id_loc, _id_bien = _seed_corr3(db_test, "C4A", "Commercial 3-6-9", "Locataire COMMERCIAL C4A", "Forfait", "")
    donnees = {"id_locataire": id_loc, "annee": "2028", "statut": "A régulariser",
               "charges_appelees": "100.00", "charges_reelles": "90.00"}
    refus = app_test.post("/regularisation/ajouter", data=donnees)
    assert refus.status_code == 200
    page = _plat(refus)
    assert forfait_texte("Locataire COMMERCIAL C4A", habitation=False) in page
    assert "Art. 23" not in page.split("Locataire COMMERCIAL C4A est au forfait")[1][:200]
    assert _lignes(db_test, id_loc) == 0
    liens = _liens_d_issue(refus.get_data(as_text=True))
    assert liens == {"lien-fiche-locataire": f"/locataires/{id_loc}/modifier"}
    envoi = _corriger_par_l_ecran(app_test, liens["lien-fiche-locataire"], "id_locataire", type_charges="Provision")
    assert envoi.status_code == 302, envoi.get_data(as_text=True)[:2000]
    apres = app_test.post("/regularisation/ajouter", data=donnees)
    assert "est au forfait de charges" not in _plat(apres)
    assert _lignes(db_test, id_loc) == 1

def test_guide_propose_une_fiche_au_type_de_charges_vide_comme_la_fonction_unique_l_accepte(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.test_doc1_s2a_corr3 import _seed as _seed_corr3
    vide, _ = _seed_corr3(db_test, "V4A", "Vide", "Locataire VIDE TYPE C4A", type_charges="")
    forfait, _ = _seed_corr3(db_test, "F4A", "Vide", "Locataire FORFAIT C4A", type_charges="Forfait")
    assert M.regularisation_possible({'regime_location': 'Vide', 'type_charges': ''}) == (True, None)
    reponse = app_test.get("/regularisation/guide?annee=2028")
    assert reponse.status_code == 200
    page = reponse.get_data(as_text=True)
    assert f'name="cr_{vide}"' in page and "Locataire VIDE TYPE C4A" in page
    assert f'name="cr_{forfait}"' not in page and page.count("Locataire FORFAIT C4A") == 1
    assert "Pas proposés cette année : Locataire FORFAIT C4A (charges au forfait).</p>" in page
    source = (RACINE / 'db/loyers.py').read_text(encoding='utf-8')
    assert "COALESCE(l.type_charges, 'Provision') = 'Provision'" not in source
