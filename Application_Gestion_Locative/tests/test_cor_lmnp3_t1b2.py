"""Documentation retirée de la version publique."""
import re

from db.fiscal.moteur_ir import calculer_ir
from db.plancher import annee_plancher
from services.preparation_fiscale_assistee import _construire_controle_qualite_fiscale

def _detail_exercice_manquant(annee, id_societe='S_T1B2'):
    dossier = {'societe': {'id_societe': id_societe}, 'annee': annee, 'statut': 'prete'}
    controle = _construire_controle_qualite_fiscale(dossier, None, {'exercice': {}})
    points = [p for p in controle['points'] if p['code'] == 'exercice_manquant']
    assert len(points) == 1
    return points[0]['detail']

CHEMIN_CLOTURE = "Finances › Comptabilité › Clôture, lien « Comptes et exercices »"
CHEMIN_SANS_CLOTURE = "Finances › Comptabilité › Vue d’ensemble, lien « Comptes et exercices »"

def _semer_s_t1b2(db_test):
    """Documentation retirée de la version publique."""
    from tests.ec1a_outils import societe as semer_societe
    semer_societe(db_test, 'S_T1B2', regime='IR', regime_2026='2072-IR', cloture='31/12')

def test_a_exercice_manquant_annee_de_demarrage_dit_ou_le_creer(db_test):
    _semer_s_t1b2(db_test)
    p = annee_plancher()
    assert _detail_exercice_manquant(p) == (
        f"Aucun exercice comptable ne couvre {p} : créez-le depuis {CHEMIN_CLOTURE} "
        f"(bouton « Créer l'exercice {p} »), puis passez-le à « ouvert » avec « Mettre à jour »."
    )

def test_g_le_chemin_cite_est_celui_du_menu_valide(db_test):
    """Documentation retirée de la version publique."""
    import navigation
    from services.preparation_fiscale_assistee import chemin_comptes_exercices
    rubriques = dict(navigation.SOUS_GROUPES['finances'])
    assert 'compta_cloture' in rubriques['Comptabilité'] and 'compta_hub' in rubriques['Comptabilité']
    assert all('compta_socle' not in cles for cles in rubriques.values())
    assert [t for c, t, _ in navigation._REPARTITION if c == 'finances'] == ['Finances']
    assert navigation._ENTREES['compta_cloture'][1] == 'Clôture'
    assert navigation._ENTREES['compta_hub'][1] == 'Vue d’ensemble'
    assert navigation._ENTREES['compta_socle'][1] == 'Comptes et exercices'
    assert chemin_comptes_exercices() == CHEMIN_CLOTURE

def test_h_module_cloture_coupe_le_chemin_passe_par_la_vue_d_ensemble(db_test, monkeypatch):
    import modules
    from services.preparation_fiscale_assistee import chemin_comptes_exercices
    monkeypatch.setattr(modules, 'module_actif', lambda ident: ident != 'compta_ailleurs')
    _semer_s_t1b2(db_test)
    assert chemin_comptes_exercices() == CHEMIN_SANS_CLOTURE
    assert f"créez-le depuis {CHEMIN_SANS_CLOTURE} (bouton" in _detail_exercice_manquant(annee_plancher())

def test_i_page_cloture_mene_toujours_a_comptes_et_exercices(db_test, app_test):
    """Documentation retirée de la version publique."""
    from tests.ec1a_outils import exercice as semer_exercice
    from tests.ec1a_outils import societe as semer_societe
    semer_societe(db_test, 'SCI-T1B2-SANS', regime='IS', regime_2026='2065-IS', cloture='31/12')
    semer_societe(db_test, 'SCI-T1B2-AVEC', regime='IS', regime_2026='2065-IS', cloture='31/12')
    semer_exercice(db_test, '2025-01-01', '2025-12-31', statut='ouvert', id_societe='SCI-T1B2-AVEC')
    for ident, avec in (('SCI-T1B2-SANS', False), ('SCI-T1B2-AVEC', True)):
        requete = {'id_societe': ident}
        if avec:
            requete['id_exercice'] = 'EX-SCI-T1B2-AVEC-2025-01-01'
        page = app_test.get('/comptabilite/cloture', query_string=requete).get_data(as_text=True)
        lien = re.search(r'<a href="([^"]*)" data-testid="cloture-lien-comptes-exercices">([^<]*)</a>', page)
        assert lien, ident
        assert lien.group(1) == f'/comptabilite/socle?id_societe={ident}' and lien.group(2) == 'Comptes et exercices'

    page = app_test.get('/comptabilite/cloture').get_data(as_text=True)
    assert 'cloture-lien-comptes-exercices' not in page

def test_j_vue_d_ensemble_lien_nomme_comme_la_page(app_test, db_test):
    page = app_test.get('/comptabilite').get_data(as_text=True)
    bloc = re.search(r'data-testid="compta-acces-rapides"[^>]*>(.*?)</nav>', page, re.S)
    assert bloc and '>Comptes et exercices</a>' in bloc.group(1) and 'Socle' not in bloc.group(1)

def test_b_exercice_manquant_autre_annee_dit_qui_peut_le_faire(db_test):
    """Documentation retirée de la version publique."""
    _semer_s_t1b2(db_test)
    autre = annee_plancher() - 1
    assert _detail_exercice_manquant(autre) == (
        f"Aucun exercice comptable ne couvre {autre} ; le logiciel ne crée que l'exercice qui suit le dernier : "
        f"demandez à votre comptable la balance de {autre}."
    )

    assert _detail_exercice_manquant(annee_plancher(), id_societe='').startswith(
        f"Aucun exercice comptable ne couvre {annee_plancher()} ; le logiciel ne crée que")

def test_c_le_bouton_cite_porte_bien_ce_libelle(app_test, db_test):
    """Documentation retirée de la version publique."""
    from pathlib import Path

    from bs4 import BeautifulSoup

    from tests.ec1a_outils import societe as semer_societe
    gabarits = Path(__file__).resolve().parent.parent / 'templates'
    socle = (gabarits / 'comptabilite_socle.html').read_text(encoding='utf-8')
    assert 'Mettre à jour' in socle and 'Mettre a jour' not in socle
    for nom in ('comptabilite_socle.html', '_bandeau_a_faire.html'):
        texte = (gabarits / nom).read_text(encoding='utf-8')
        assert 'Initialiser le socle' not in texte and "Créer l'exercice" not in texte, nom
    for nom in ('preparation_fiscale_assistee.py', 'preparation_fiscale_gestes.py'):
        texte = (gabarits.parent / 'services' / nom).read_text(encoding='utf-8')
        assert 'Initialiser le socle' not in texte and "Créer l'exercice" not in texte, nom
    semer_societe(db_test, 'SCI-T1B2-SOCLE', regime='IR', regime_2026='2072-IR', cloture='31/12')
    p = annee_plancher()
    page = BeautifulSoup(app_test.get('/comptabilite/socle?id_societe=SCI-T1B2-SOCLE').get_data(as_text=True),
                         'html.parser')
    bouton = page.select_one('.card-body.border-bottom button[data-bs-toggle="modal"]')
    assert bouton is not None
    libelle_rendu = bouton.get_text(' ', strip=True)
    assert libelle_rendu == f"Créer l'exercice {p}"
    assert f"(bouton « {libelle_rendu} »)" in _detail_exercice_manquant(p, id_societe='SCI-T1B2-SOCLE')

NOTE_ASSIETTE = (
    "La ligne 211 ne déclare que la part loyer des encaissements (au prorata loyer / charges du mois facturé) : "
    "les provisions de charges encaissées ne sont jamais déclarées en recettes. La ligne 225 ne reçoit que les "
    "charges non récupérées que vous avez constatées (départ du locataire, vacance du bien) ; tant que le "
    "locataire est en place, les charges récupérables payées sont neutres. Un loyer compte dans l'année où il "
    "est payé (date de la banque, sinon des paiements saisis), quel que soit le mois facturé ; sans preuve de "
    "paiement (date d'une autre année, montant qui ne correspond pas, ou aucune date), il reste compté dans "
    "l'année du mois facturé et il est signalé. Les années antérieures affichées suivent les mêmes règles."
)

def test_d_note_assiette_exacte_sans_date_ni_lot(db_test):
    from tests.ir4_outils import N, SOC
    from tests.ir4b_outils import SEMIS
    SEMIS['P-1'](db_test)
    note = calculer_ir(SOC, N)['temoins']['note_assiette']
    assert note == NOTE_ASSIETTE
    for interdit in ('16/07', '18/10', '2026', 'C1-h2-a', 'lot', 'LOYER', 'PAYÉ', 'ENCAISSÉES', 'Règle'):
        assert interdit not in note, interdit

def test_e_note_assiette_rendue_sur_la_page_fiscale(app_test, db_test):
    from tests.ir4_outils import N, SOC
    from tests.ir4b_outils import SEMIS
    SEMIS['P-1'](db_test)
    html = app_test.get(f'/fiscal?societe={SOC}&annee={N}').get_data(as_text=True)
    texte = re.sub(r'\s+', ' ', html.replace('&#39;', "'"))
    assert NOTE_ASSIETTE in texte

def test_f_libelles_du_socle_accentues():
    from pathlib import Path
    source = (Path(__file__).resolve().parent.parent / 'services' / 'comptes_exercices.py').read_text(encoding='utf-8')
    for attendu in ('"Compte bancaire provisoire à vérifier"', '"À préciser"',
                    '"Provisoire à vérifier"', 'f"Exercice {annee} à vérifier - {nom_entite}"'):
        assert attendu in source, attendu
    assert 'a verifier' not in source
