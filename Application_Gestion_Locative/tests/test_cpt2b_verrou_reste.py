"""Documentation retirée de la version publique."""
import re
import warnings
from pathlib import Path

RACINE_APP = Path(__file__).resolve().parent.parent
DOSSIERS_SCANNES = ('db', 'routes', 'services', 'templates', 'scripts', 'static')
SUFFIXES_IGNORES = {'.pyc', '.png', '.jpg', '.jpeg', '.gif', '.ico', '.pdf', '.db', '.woff', '.woff2', '.ttf'}

MOTIF_V1 = re.compile(
    r'loyer_hc_appele(?:(?!loyer_hc_appele|charges_appelees)[\s\S]){0,160}?\+(?:(?!loyer_hc_appele)[\s\S]){0,160}?charges_appelees'
    r'|charges_appelees(?:(?!loyer_hc_appele|charges_appelees)[\s\S]){0,160}?\+(?:(?!charges_appelees)[\s\S]){0,160}?loyer_hc_appele')
MOTIF_V2_SELECT = re.compile(r'SELECT\b(?:(?!\bFROM\b)[\s\S]){0,600}?\bFROM\s+flux_financiers\b', re.I)
MOTIF_V2_ETOILE = re.compile(r'\bf?\.?\*\s*[,\n ]|SELECT\s+\*|\bf\.\*')
MOTIF_V3 = re.compile(r'appel_propre_flux\(\s*\{')
MOTIF_V4 = re.compile(r'\bdate_remise\b')
MOTIF_T1 = re.compile(r'\btva_appelee\b')
MOTIF_T2 = re.compile(r'\btaux_tva_pdm\b')
MOTIF_T3 = re.compile(r'\babandon_ttc\s*\(')

def compter_v1(texte):
    return len(MOTIF_V1.findall(texte))

def compter_v2(texte):
    n = 0
    for m in MOTIF_V2_SELECT.finditer(texte):
        bloc = m.group(0)
        if 'charges_appelees' in bloc and not MOTIF_V2_ETOILE.search(bloc) and not re.search(r'\bremise_base\b', bloc):
            n += 1
    return n

def _par_motif(motif):
    return lambda texte: len(motif.findall(texte))

COMPTEURS = {
    'V1': compter_v1, 'V2': compter_v2, 'V3': _par_motif(MOTIF_V3), 'V4': _par_motif(MOTIF_V4),
    'T1': _par_motif(MOTIF_T1), 'T2': _par_motif(MOTIF_T2), 'T3': _par_motif(MOTIF_T3),
}

LISTES = {

    'V1': {
        'db/fiscal/creances.py': 1,
        'db/fiscal/encaissements.py': 1,
        'db/fiscal/tva_lmnp.py': 0,
        'db/loyers.py': 2,
        'db/schema.py': 1,
        'db/ventilation_loyers.py': 5,
        'routes/fiscal.py': 1,
    },

    'V2': {
        'db/fiscal/creances.py': 3,
        'db/fiscal/moteur_ir.py': 1,
        'db/fiscal/par_regime.py': 1,
        'db/indexation_garage.py': 1,
        'db/loyers.py': 2,
        'db/schema.py': 1,
        'services/ecritures_controle.py': 1,
    },

    'V3': {},

    'V4': {
        'db/fiscal/creances.py': 2,
        'db/garde_exercice_clos.py': 3,
        'db/loyers.py': 19,
        'db/migration_remise_loyer.py': 8,
        'db/schema.py': 4,
        'db/ventilation_loyers.py': 13,
        'routes/flux.py': 1,
        'routes/locatif/dg.py': 12,
        'services/export_excel_service.py': 1,
        'services/export_paiements_comptable.py': 5,
        'templates/flux_liste.html': 1,
    },

    'T1': {
        'db/avis_tva.py': 1,
        'db/fiscal/tva_echeance.py': 10,

        'db/tva_saisie.py': 3,

        'db/loyers.py': 5,

        'db/fin_loyer.py': 3,

        'db/migration_tva_loyers.py': 9,
        'db/quittances_presentation.py': 1,
        'db/quittances_tva.py': 3,
        'db/relances_tva.py': 1,
        'db/schema.py': 2,
        'db/tva_loyers.py': 9,
        'services/mention_decompte.py': 1,

    },
    'T2': {
        'db/avis_tva.py': 1,
        'db/fiscal/tva_echeance.py': 10,

        'db/tva_saisie.py': 3,

        'db/loyers.py': 2,

        'db/fin_loyer.py': 1,
        'db/migration_tva_loyers.py': 13,
        'db/quittances_presentation.py': 1,
        'db/quittances_tva.py': 3,
        'db/relances_tva.py': 1,
        'db/schema.py': 8,
        'db/tva_loyers.py': 4,

    },
    'T3': {
        'db/tva_loyers.py': 1,
    },
}

def fichiers_production(racine=RACINE_APP):
    """Documentation retirée de la version publique."""
    fichiers = []
    for dossier in DOSSIERS_SCANNES:
        base = racine / dossier
        if base.is_dir():
            fichiers.extend(p for p in base.rglob('*') if p.is_file())
    fichiers.extend(p for p in racine.glob('*.py') if p.is_file())
    return [p for p in sorted(fichiers) if '__pycache__' not in p.parts and p.suffix.lower() not in SUFFIXES_IGNORES]

def compter_par_fichier(compteur, racine=RACINE_APP):
    """Documentation retirée de la version publique."""
    comptes = {}
    for chemin in fichiers_production(racine):
        n = compteur(chemin.read_bytes().decode('utf-8', errors='replace'))
        if n:
            comptes[chemin.relative_to(racine).as_posix()] = n
    return comptes

def ecarts_cliquet(comptes, liste_blanche):
    """Documentation retirée de la version publique."""
    nouveaux = sorted(f for f in comptes if f not in liste_blanche)
    hausses = {f: (liste_blanche[f], n) for f, n in comptes.items() if f in liste_blanche and n > liste_blanche[f]}
    baisses = {f: (a, comptes.get(f, 0)) for f, a in liste_blanche.items() if comptes.get(f, 0) < a}
    return nouveaux, hausses, baisses

import pytest

@pytest.mark.parametrize('nom', sorted(COMPTEURS))
def test_le_depot_respecte_le_cliquet(nom):
    comptes = compter_par_fichier(COMPTEURS[nom])
    nouveaux, hausses, baisses = ecarts_cliquet(comptes, LISTES[nom])
    for fichier, (autorise, reel) in sorted(baisses.items()):
        warnings.warn(f"CLIQUET {nom} à resserrer : {fichier} passe de {autorise} à {reel} occurrence(s) ; "
                      f"mettre la liste blanche à {reel}.", UserWarning)
    assert not nouveaux, (f"{nom} : fichier neuf qui matche (aucun lecteur neuf du reste dû ni source neuve de TVA hors de la "
                          f"porte) : {nouveaux}. Passer par db/ventilation_loyers.py, ou justifier et lister le fichier.")
    assert not hausses, f"{nom} : le compte AUGMENTE (fichier: (autorisé, réel)) : {hausses}."

def test_le_perimetre_est_la_production_seule():
    fichiers = {p.relative_to(RACINE_APP).as_posix() for p in fichiers_production()}
    assert 'db/ventilation_loyers.py' in fichiers and 'routes/flux.py' in fichiers
    assert not [f for f in fichiers if f.startswith('tests/')]
    assert not [f for f in fichiers if '__pycache__' in f]

def test_v1_detecte_l_addition_dans_les_deux_ordres_et_sur_plusieurs_lignes():
    assert compter_v1("SELECT SUM(COALESCE(f.loyer_hc_appele,0)\n + COALESCE(f.charges_appelees,0))") == 1
    assert compter_v1("x = int(f.get('charges_appelees') or 0) + int(f.get('loyer_hc_appele') or 0)") == 1
    assert compter_v1("a = f['loyer_hc_appele'] + f['charges_appelees']") == 1

def test_v1_ne_detecte_pas_la_porte():
    assert compter_v1("appel_propre_flux(f)") == 0
    assert compter_v1("sql_appel_propre('f')") == 0
    assert compter_v1("loyer = f['loyer_hc_appele']\ncharges = f['charges_appelees']\ntotal = loyer") == 0

def test_v2_select_sans_remise_base_detecte_avec_remise_base_ou_etoile_non():
    sans = "SELECT f.loyer_hc_appele, f.charges_appelees FROM flux_financiers f"
    avec = "SELECT f.loyer_hc_appele, f.charges_appelees, f.remise_base FROM flux_financiers f"
    assert compter_v2(sans) == 1
    assert compter_v2(avec) == 0
    assert compter_v2("SELECT * FROM flux_financiers") == 0
    assert compter_v2("SELECT f.* FROM flux_financiers f") == 0
    assert compter_v2("SELECT f.id_transaction FROM flux_financiers f") == 0

def test_v3_detecte_le_dict_fabrique_pas_la_ligne():
    assert _par_motif(MOTIF_V3)("appel_propre_flux({'loyer_hc_appele': 1})") == 1
    assert _par_motif(MOTIF_V3)("appel_propre_flux(\n    {'loyer_hc_appele': 1})") == 1
    assert _par_motif(MOTIF_V3)("appel_propre_flux(ligne)") == 0

def test_v4_date_remise_compte_pas_date_remise_cles():
    compteur = _par_motif(MOTIF_V4)
    assert compteur("ligne['date_remise']") == 1
    assert compteur("date_remise_cles = x\nrestitutions_dg.date_remise_cles") == 0

def test_t1_t2_t3_detectent_les_sources_de_tva_dans_une_source_fabriquee():
    assert COMPTEURS['T1']("x = flux['tva_appelee']") == 1
    assert COMPTEURS['T1']("tva_appelee_totale = 1") == 0
    assert COMPTEURS['T2']("if taux_tva_pdm:") == 1
    assert COMPTEURS['T3']("net = abandon_ttc(37, 1000)") == 1
    assert COMPTEURS['T3']("net = abandon_ttc (37, 1000)") == 1
    assert COMPTEURS['T3']("# abandon_ttc : la définition") == 0
    assert COMPTEURS['T3']("def ajoute_une_fonction(flux):\n    return flux['loyer_hc_appele']") == 0

def test_k1_temoin_positif_un_sixieme_lecteur_du_fige_fait_tomber_t1_et_t2():

    cinq = ('db/avis_tva.py', 'db/fiscal/tva_echeance.py', 'db/quittances_presentation.py', 'db/quittances_tva.py',
            'db/relances_tva.py')
    for nom in ('T1', 'T2'):
        comptes = compter_par_fichier(COMPTEURS[nom])
        assert all(comptes.get(f, 0) > 0 and f in LISTES[nom] for f in cinq), (nom, {f: comptes.get(f) for f in cinq})
        assert 'db/ventilation_loyers.py' not in LISTES[nom] and 'db/ventilation_loyers.py' not in comptes, nom
        comptes['db/sixieme_lecteur.py'] = 1
        assert ecarts_cliquet(comptes, LISTES[nom])[0] == ['db/sixieme_lecteur.py'], nom

def test_cliquet_fichier_neuf_refuse_hausse_refusee_baisse_toleree():
    liste = {'a.py': 3}
    assert ecarts_cliquet({'a.py': 3, 'neuf.py': 1}, liste) == (['neuf.py'], {}, {})
    assert ecarts_cliquet({'a.py': 3}, liste) == ([], {}, {})
    assert ecarts_cliquet({'a.py': 4}, liste) == ([], {'a.py': (3, 4)}, {})
    assert ecarts_cliquet({'a.py': 2}, liste) == ([], {}, {'a.py': (3, 2)})
    assert ecarts_cliquet({}, liste) == ([], {}, {'a.py': (3, 0)})

def test_cliquet_compte_par_fichier_pas_en_global():
    """Documentation retirée de la version publique."""
    liste = {'a.py': 10, 'b.py': 10}
    comptes = {'a.py': 11, 'b.py': 9}
    assert sum(comptes.values()) == sum(liste.values())
    nouveaux, hausses, baisses = ecarts_cliquet(comptes, liste)
    assert (nouveaux, hausses, baisses) == ([], {'a.py': (10, 11)}, {'b.py': (10, 9)})

def _racine_fictive(tmp_path, fichiers):
    for chemin, texte in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_bytes(texte.encode('utf-8'))
    return tmp_path

def test_un_fichier_fictif_neuf_qui_lit_une_source_de_tva_est_rouge(tmp_path):
    """Documentation retirée de la version publique."""
    racine = _racine_fictive(tmp_path, {
        'db/fiscal/tva_neuf.py': "def f(flux):\n    return flux['tva_appelee']\n",
        'db/fiscal/appel_neuf.py': "def g():\n    return abandon_ttc(37, 1000)\n",
        'db/fiscal/sans_motif.py': "def h(flux):\n    return flux['loyer_hc_appele']\n",
        'db/tva_loyers.py': "def abandon_ttc(a, b):\n    return a\n",
        'tests/test_x.py': "flux['tva_appelee']; abandon_ttc(1, 2)\n",
    })
    blanche_t1, blanche_t3 = {}, {'db/tva_loyers.py': 1}
    assert ecarts_cliquet(compter_par_fichier(COMPTEURS['T1'], racine), blanche_t1)[0] == ['db/fiscal/tva_neuf.py']
    assert ecarts_cliquet(compter_par_fichier(COMPTEURS['T3'], racine), blanche_t3)[0] == ['db/fiscal/appel_neuf.py']
    assert 'db/fiscal/sans_motif.py' not in compter_par_fichier(COMPTEURS['T1'], racine)
    assert 'db/fiscal/sans_motif.py' not in compter_par_fichier(COMPTEURS['T3'], racine)
    assert 'tests/test_x.py' not in compter_par_fichier(COMPTEURS['T1'], racine)

def test_un_fichier_fictif_neuf_qui_additionne_loyer_et_charges_est_rouge(tmp_path):
    racine = _racine_fictive(tmp_path, {
        'services/neuf.py': "total = f['loyer_hc_appele'] + f['charges_appelees']\n",
        'services/porte.py': "total = appel_propre_flux(f)\n",
        'racine.py': "# loyer_hc_appele + charges_appelees\n",
    })
    comptes = compter_par_fichier(COMPTEURS['V1'], racine)
    assert comptes == {'racine.py': 1, 'services/neuf.py': 1}
    assert ecarts_cliquet(comptes, {})[0] == ['racine.py', 'services/neuf.py']

def test_le_texte_est_lu_en_utf8_avec_remplacement(tmp_path):
    racine = _racine_fictive(tmp_path, {'db/x.py': "# é\n"})
    (racine / 'db' / 'y.py').write_bytes(b"\xff\xfe a = f['tva_appelee']\n")
    assert compter_par_fichier(COMPTEURS['T1'], racine) == {'db/y.py': 1}

def test_t4_la_troisieme_source_tva3_n_est_lue_que_par_le_geste_en_un_seul_appel():
    """Documentation retirée de la version publique."""
    texte = (RACINE_APP / "db" / "loyers.py").read_text(encoding="utf-8", errors="replace")
    assert len(re.findall(r"\betats_tva_biens\(", texte)) == 1
    assert texte.count("from db.fiscal.tva_etat_bien import") == 1
    assert not re.search(r"^from db\.fiscal|^import db\.fiscal", texte, re.M)
    assert "nature_loyer_tva" not in texte and "tva_nature_loyer" not in texte
    assert texte.count("MSG_REMISE_BIEN_TAXE =") == 1 and texte.count("MSG_REMISE_TVA_A_RENSEIGNER =") == 1
