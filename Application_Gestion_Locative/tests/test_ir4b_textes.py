"""Documentation retirée de la version publique."""
import copy

from bs4 import BeautifulSoup

from tests.ir4_outils import N, SOC, semer_variante, sql
from tests.ir4b_outils import semer_p3, semer_s_ir4b
from tests.test_ir4b_depose import CASE, _deposer
from tests.test_ir4b_detail import _semer_autre_societe
from tests.test_ir4b_ecran import (
    ADRESSE_ZZ, ROUTES, T_D, T_E, _adresse, _alertes, _creer, _formulaire_creation, _geste, _html, _ligne, _ligne_cle, _lue,
    _n, _poster, _semer_cle_hors_cadre, _soupe, _suivre,
)
from tests.test_ir4b_ecran_vide import _geste as _geste_offre, _semer_c22

T_B = "Non réparti (parts non attribuées ou en attente)"
LIEN_DEPENSES = 'Voir les dépenses'
BATIMENTS = (('IV-1', 'B2'), ('IV-2', 'B3'), ('IV-3', 'GAR'), ('IV-4', 'LOG'))

def test_t_b_la_cellule_de_la_ligne_non_reparti_est_comparee_en_entier(app_test, db_test):
    _semer_c22(db_test)
    ligne = _soupe(app_test).select_one('tr[data-testid="fiscal-2072-non-reparti"]')
    assert [_n(c.get_text()) for c in ligne.find_all('td')][0] == T_B

def _affirmer_lien_dupliquer(ligne):
    """Documentation retirée de la version publique."""
    liens = ligne.select('a[data-testid="fiscal-2072-cle-dupliquer"]')
    assert len(liens) == 1 and _n(liens[0].get_text()) == 'Dupliquer'
    assert liens[0]['href'] == f'{ROUTES}?annee={N}&dupliquer={ligne["data-id"]}#fiscal-2072-cles'
    assert ligne.select('form[data-testid="fiscal-2072-cle-dupliquer"]') == []

def test_carte_des_cles_titre_en_tetes_aria_labels_et_boutons(app_test, db_test):
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', 'Deux immeubles', B2='50', LOG='50'))
    soupe = _soupe(app_test)
    carte = soupe.select_one('[data-testid="fiscal-2072-cles"]')
    assert _n(carte.select_one('.card-header').get_text()) == 'Clés de répartition'
    assert [_n(th.get_text()) for th in carte.select('thead th')] == ['Nom et note', 'Pourcentages', 'Emploi', '']
    ligne = _ligne_cle(soupe, 'Surfaces')
    assert ligne.select_one('input[name="nom"]')['aria-label'] == 'Nom de la clé'
    assert ligne.select_one('input[name="note"]')['aria-label'] == 'Note de la clé'
    assert [_n(b.get_text()) for b in ligne.select('button')] == ['Renommer / noter', 'Archiver']
    _affirmer_lien_dupliquer(ligne)
    assert ligne.select('[data-testid="fiscal-2072-cle-archivee"]') == []
    etiquettes = [_n(label.get_text()) for label in _formulaire_creation(soupe).select('label')]
    assert etiquettes == ['Nom de la clé', 'Note'] + [f'{numero} {_adresse(soupe, bien)} (%)' for numero, bien in BATIMENTS]

def test_cle_archivee_mention_archivee_bouton_reactiver_et_cellule_entiere(app_test, db_test):
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', 'Deux immeubles', B2='50', LOG='50'))
    soupe = _soupe(app_test)
    formulaire = _ligne(soupe, 'D-TF-COM').select_one('form[data-testid="fiscal-2072-charge-menu"]')
    assert formulaire.select_one('select')['aria-label'] == 'Clé de répartition'
    assert _n(formulaire.select_one('button').get_text()) == 'Appliquer'
    _suivre(app_test, _poster(app_test, formulaire, id_cle=_ligne_cle(soupe, 'Surfaces')['data-id']))
    _suivre(app_test, _geste(app_test, _soupe(app_test), 'Surfaces', 'archiver'))
    soupe = _soupe(app_test)
    ligne = _ligne_cle(soupe, 'Surfaces')
    assert _n(ligne.select_one('[data-testid="fiscal-2072-cle-archivee"]').get_text()) == 'archivée'
    assert [_n(b.get_text()) for b in ligne.select('button')] == ['Renommer / noter', 'Réactiver']
    _affirmer_lien_dupliquer(ligne)
    assert _lue(_ligne(soupe, 'D-TF-COM'))[2] == 'Surfaces (archivée)'

def test_t_d_la_cellule_entiere_de_chaque_motif(app_test, db_test):
    _semer_autre_societe(db_test)
    sql(db_test, "INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, "
                 "date_evenement, montant, date_saisie) VALUES (?, '', NULL, ?, 'vacance', ?, 1800, ?)",
        (SOC, N, f'{N}-12-31', f'{N}-12-31'))
    soupe = _soupe(app_test)
    attendu = {('regularisation', f'{SOC}|{N}'): 'regularisation', ('constat', '1'): 'autre_societe',
               ('constat', '2'): 'constat', ('depense', 'D-AUT-ASS'): 'autre_societe'}
    for (origine, ident), motif in attendu.items():
        suite = f' {LIEN_DEPENSES}' if motif == 'autre_societe' else ''
        assert _lue(_ligne(soupe, ident, origine))[2] == T_D[motif] + suite, (origine, ident)

def test_t_e_le_bloc_entier_avec_son_lien(app_test, db_test, monkeypatch):
    import routes.fiscal as rf
    semer_p3(db_test)
    reel = rf.get_synthese_2072

    def falsifiee(*args, **kwargs):
        synthese = copy.deepcopy(reel(*args, **kwargs))
        synthese['charges_communes']['lignes_fermees'].append({'code': '250', 'libelle': 'Intérêts des emprunts', 'ecart': 1234})
        return synthese
    monkeypatch.setattr(rf, 'get_synthese_2072', falsifiee)
    blocs = _soupe(app_test).select('[data-testid="fiscal-2072-ligne-fermee"]')
    assert len(blocs) == 1
    assert _n(blocs[0].get_text(' ')) == T_E.format(libelle='Intérêts des emprunts', montant='12,34 €') + f' {LIEN_DEPENSES}'

def test_champs_de_l_annee_deposee_case_aria_label_et_repere_sur_chaque_formulaire(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'GAR0')
    _deposer(db_test)
    champs = _soupe(app_test).select('[data-testid="fiscal-2072-champs-depose"]')
    assert len(champs) == 6
    for bloc in champs:
        assert _n(bloc.select_one('label').get_text()) == CASE
        motif = bloc.select_one('input[name="motif"]')
        assert motif['aria-label'] == 'Motif du changement' and motif['placeholder'] == 'Motif'

def test_etiquette_entiere_du_champ_d_un_bien_hors_du_cadre_iv(app_test, db_test):
    soupe = _semer_cle_hors_cadre(app_test, db_test)
    page = BeautifulSoup(_html(_geste(app_test, soupe, 'Hors cadre', 'dupliquer')), 'html.parser')
    creation = _formulaire_creation(page)
    champ = creation.select_one('input[name="part_ZZ"]')
    assert _n(creation.select_one(f'label[for="{champ["id"]}"]').get_text()) == f"{ADRESSE_ZZ} (hors de la déclaration de l'année) (%)"

def test_refus_cle_archivee_message_entier_rien_d_ecrit(app_test, db_test):
    semer_s_ir4b(db_test)
    _suivre(app_test, _creer(app_test, 'Surfaces', B2='50', LOG='50'))
    soupe = _soupe(app_test)
    id_cle = _ligne_cle(soupe, 'Surfaces')['data-id']
    _suivre(app_test, _geste(app_test, soupe, 'Surfaces', 'archiver'))
    reponse = app_test.post(f'{ROUTES}/cle-charge', data={'annee': str(N), 'origine': 'depense', 'id_origine': 'D-TF-COM', 'id_cle': id_cle})
    assert "Cette clé est archivée : réactivez-la d'abord." in _alertes(_html(reponse))
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles") == [(0,)]

def test_refus_offert_pour_un_logement_message_entier_rien_d_ecrit(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    reponse = _poster(app_test, _geste_offre(_soupe(app_test), 'APV', 'non_offert'), offre='offert')
    assert reponse.status_code == 200
    assert "Pour un logement, la date se saisit sur la fiche du bien, carte « Mise en location »." in _alertes(reponse.get_data(as_text=True))
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles WHERE origine = 'immeuble'") == [(0,)]
