"""Documentation retirée de la version publique."""
import html

import pytest

from tests.aides_neutres_c1i_b import _sql as sql

SOC = 'SOC-H4'

def _annonces(app):
    with app.session_transaction() as session:
        return [texte for _, texte in session.get('_flashes', [])]

def _visible(app, reponse):
    """Documentation retirée de la version publique."""
    return html.unescape(reponse.get_data(as_text=True)) + ' ' + ' '.join(_annonces(app))

def _lire(db, table, cle, ident, colonne):
    return sql(db, f"SELECT {colonne} FROM {table} WHERE {cle} = ?", (ident,))[0][0]

@pytest.mark.parametrize('saisie', ['-5', '-5,50', '-0,01'])
def test_p4_un_montant_negatif_recoit_un_texte_propre_au_negatif(saisie):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import SaisieIllisible, centimes_saisis
    with pytest.raises(SaisieIllisible) as info:
        centimes_saisis({'montant': saisie}, 'montant', 'Montant fictif')
    texte = str(info.value)
    assert f"La saisie « {saisie} » du champ « Montant fictif » ne peut pas être négative. Rien n'a été enregistré." in texte
    assert "n'est pas un nombre lisible" not in texte

@pytest.mark.parametrize('saisie', ['-5', '-7,5', '- 5'])
def test_p4_un_taux_negatif_recoit_un_texte_propre_au_negatif(saisie):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import SaisieIllisible, taux_saisi
    with pytest.raises(SaisieIllisible) as info:
        taux_saisi({'taux': saisie}, 'taux', 'Taux fictif')
    texte = str(info.value)
    assert f"La saisie « {saisie} » du champ « Taux fictif » ne peut pas être négative. Rien n'a été enregistré." in texte
    assert "n'est pas un nombre lisible" not in texte

def test_p4_un_nombre_vraiment_illisible_garde_son_texte():
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import SaisieIllisible, centimes_saisis, taux_saisi
    for lecteur in (centimes_saisis, taux_saisi):
        with pytest.raises(SaisieIllisible) as info:
            lecteur({'c': 'douze'}, 'c', 'Champ fictif')
        assert "n'est pas un nombre lisible" in str(info.value)
        assert 'négative' not in str(info.value)

def test_p4_le_lecteur_d_entier_lit_les_chiffres_et_refuse_le_reste():
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import SaisieIllisible, entier_saisi
    assert entier_saisi({'n': '30'}, 'n', 'Nombre fictif') == 30
    assert entier_saisi({'n': '1 200'}, 'n', 'Nombre fictif') == 1200
    assert entier_saisi({'n': '0'}, 'n', 'Nombre fictif') == 0
    assert entier_saisi({'n': ''}, 'n', 'Nombre fictif') == 0
    assert entier_saisi({}, 'n', 'Nombre fictif') == 0
    for illisible in ('douze', '1e2', '1_5', 'inf', 'nan', '+5', '12,50', '1.5', '1' * 13):
        with pytest.raises(SaisieIllisible) as info:
            entier_saisi({'n': illisible}, 'n', 'Nombre fictif')
        assert 'Nombre fictif' in str(info.value) and illisible in str(info.value)
    with pytest.raises(SaisieIllisible) as info:
        entier_saisi({'n': '-5'}, 'n', 'Nombre fictif')
    assert "ne peut pas être négative" in str(info.value)

def test_p14_le_champ_vide_en_modification_devient_null_jamais_zero():
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import AUCUNE, nul_conserve
    base = {'champ': 3000}
    assert nul_conserve({'champ': ''}, 'champ', base, 0) is None
    assert nul_conserve({'champ': '   '}, 'champ', base, 0) is None
    assert nul_conserve({}, 'champ', base, 0) is None
    assert nul_conserve({'champ': '0'}, 'champ', base, 0) == 0
    assert nul_conserve({'champ': '50'}, 'champ', base, 5000) == 5000
    assert nul_conserve({'champ': ''}, 'champ', {'champ': None}, 0) is None
    assert nul_conserve({'champ': ''}, 'champ', AUCUNE, 0) == 0
    assert nul_conserve({'champ': ''}, 'champ', None, 0) == 0

def test_p14_une_colonne_qui_n_accepte_pas_null_refuse_en_nommant_le_champ():
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import SaisieIllisible, nul_conserve
    with pytest.raises(SaisieIllisible) as info:
        nul_conserve({'c': ''}, 'c', {'c': 3.5}, 0.0, libelle='Commission (%)', null_accepte=False)
    assert 'Commission (%)' in str(info.value) and "Rien n'a été enregistré" in str(info.value)
    assert nul_conserve({'c': ''}, 'c', {'c': None}, 0.0, libelle='Commission (%)', null_accepte=False) is None
    assert nul_conserve({'c': '0'}, 'c', {'c': 3.5}, 0.0, libelle='Commission (%)', null_accepte=False) == 0.0

def _contrat(db, preavis=125, montant=125):
    from db.fournisseurs import add_contrat, add_fournisseur
    from tests.ir4_outils import societe
    societe(db, SOC)
    id_fournisseur = add_fournisseur({'nom': 'Fournisseur fictif', 'famille': 'Autre'})
    return add_contrat({'id_fournisseur': id_fournisseur, 'id_societe': SOC, 'objet': 'Objet fictif', 'statut': 'Actif',
                        'preavis_jours': preavis, 'montant_annuel_cents': montant}), id_fournisseur

def _poster_contrat(app_test, id_contrat, id_fournisseur, **champs):
    donnees = {'id_fournisseur': id_fournisseur, 'objet': 'Objet fictif', 'statut': 'Actif', 'id_bien': '', 'id_societe': SOC}
    donnees.update(champs)
    return app_test.post(f'/fournisseurs/contrats/{id_contrat}/modifier', data=donnees)

def test_p14_contrat_les_champs_vides_deviennent_null(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_contrat, id_fournisseur = _contrat(db_test)
    _poster_contrat(app_test, id_contrat, id_fournisseur, preavis_jours='', montant_annuel_cents='')
    assert _lire(db_test, 'contrats_fournisseurs', 'id_contrat', id_contrat, 'preavis_jours') is None
    assert _lire(db_test, 'contrats_fournisseurs', 'id_contrat', id_contrat, 'montant_annuel_cents') is None

def test_p14_contrat_un_zero_saisi_reste_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_contrat, id_fournisseur = _contrat(db_test)
    _poster_contrat(app_test, id_contrat, id_fournisseur, preavis_jours='0', montant_annuel_cents='0')
    assert _lire(db_test, 'contrats_fournisseurs', 'id_contrat', id_contrat, 'preavis_jours') == 0
    assert _lire(db_test, 'contrats_fournisseurs', 'id_contrat', id_contrat, 'montant_annuel_cents') == 0

@pytest.mark.parametrize('saisie', ['douze', '1e2', '1_5', '-5', '12,5'])
def test_p13_le_preavis_illisible_est_refuse_en_nommant_le_champ_et_rien_n_est_ecrit(app_test, db_test, saisie):
    """Documentation retirée de la version publique."""
    id_contrat, id_fournisseur = _contrat(db_test)
    reponse = _poster_contrat(app_test, id_contrat, id_fournisseur, preavis_jours=saisie)
    visible = _visible(app_test, reponse)
    assert f"La saisie « {saisie} » du champ « Préavis (jours) »" in visible
    assert _lire(db_test, 'contrats_fournisseurs', 'id_contrat', id_contrat, 'preavis_jours') == 125

def test_p4_contrat_un_montant_negatif_est_refuse_a_l_ecran_et_rien_n_est_ecrit(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_contrat, id_fournisseur = _contrat(db_test)
    reponse = _poster_contrat(app_test, id_contrat, id_fournisseur, montant_annuel_cents='-5')
    visible = _visible(app_test, reponse)
    assert "ne peut pas être négative" in visible and "n'est pas un nombre lisible" not in visible
    assert _lire(db_test, 'contrats_fournisseurs', 'id_contrat', id_contrat, 'montant_annuel_cents') == 125

def test_p14_contrat_une_valeur_saisie_s_ecrit(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_contrat, id_fournisseur = _contrat(db_test)
    _poster_contrat(app_test, id_contrat, id_fournisseur, preavis_jours='45', montant_annuel_cents='600,50')
    assert _lire(db_test, 'contrats_fournisseurs', 'id_contrat', id_contrat, 'preavis_jours') == 45
    assert _lire(db_test, 'contrats_fournisseurs', 'id_contrat', id_contrat, 'montant_annuel_cents') == 60050

def test_p14_gestionnaire_les_champs_vides_deviennent_null_et_la_fiche_se_lit(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.gestionnaires import insert_gestionnaire
    ident = insert_gestionnaire({'nom': 'Gestionnaire fictif', 'taux_honoraires_pct': 12.5, 'forfait_honoraires_centimes': 125})
    reponse = app_test.post(f'/gestionnaires/{ident}/modifier',
                            data={'nom': 'Gestionnaire fictif', 'taux_honoraires_pct': '', 'forfait_honoraires_centimes': ''})
    assert reponse.status_code in (200, 302)
    assert _lire(db_test, 'gestionnaires', 'id_gestionnaire', ident, 'taux_honoraires_pct') is None
    assert _lire(db_test, 'gestionnaires', 'id_gestionnaire', ident, 'forfait_honoraires_centimes') is None
    assert app_test.get(f'/gestionnaires/{ident}').status_code == 200
    assert app_test.get(f'/gestionnaires/{ident}/modifier').status_code == 200
    assert app_test.get('/gestionnaires').status_code == 200

def test_p14_gestionnaire_un_zero_saisi_reste_zero_et_un_negatif_est_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.gestionnaires import insert_gestionnaire
    ident = insert_gestionnaire({'nom': 'Gestionnaire fictif', 'taux_honoraires_pct': 12.5, 'forfait_honoraires_centimes': 125})
    app_test.post(f'/gestionnaires/{ident}/modifier',
                  data={'nom': 'Gestionnaire fictif', 'taux_honoraires_pct': '0', 'forfait_honoraires_centimes': '0'})
    assert _lire(db_test, 'gestionnaires', 'id_gestionnaire', ident, 'taux_honoraires_pct') == 0
    assert _lire(db_test, 'gestionnaires', 'id_gestionnaire', ident, 'forfait_honoraires_centimes') == 0
    sql(db_test, "UPDATE gestionnaires SET taux_honoraires_pct = 12.5 WHERE id_gestionnaire = ?", (ident,))
    reponse = app_test.post(f'/gestionnaires/{ident}/modifier', data={'nom': 'Gestionnaire fictif', 'taux_honoraires_pct': '-5'})
    visible = _visible(app_test, reponse)
    assert "« -5 »" in visible and "ne peut pas être négative" in visible
    assert _lire(db_test, 'gestionnaires', 'id_gestionnaire', ident, 'taux_honoraires_pct') == 12.5

def test_p14_syndic_le_champ_vide_devient_null_et_la_fiche_se_lit(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.syndics import insert_syndic
    ident = insert_syndic({'nom': 'Syndic fictif', 'honoraires_syndic_annuel_centimes': 125})
    app_test.post(f'/syndics/{ident}/modifier', data={'nom': 'Syndic fictif', 'honoraires_syndic_annuel_centimes': ''})
    assert _lire(db_test, 'syndics', 'id_syndic', ident, 'honoraires_syndic_annuel_centimes') is None
    assert app_test.get(f'/syndics/{ident}').status_code == 200
    assert app_test.get(f'/syndics/{ident}/modifier').status_code == 200
    assert app_test.get('/syndics').status_code == 200

def test_p14_syndic_un_zero_saisi_reste_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.syndics import insert_syndic
    ident = insert_syndic({'nom': 'Syndic fictif', 'honoraires_syndic_annuel_centimes': 125})
    app_test.post(f'/syndics/{ident}/modifier', data={'nom': 'Syndic fictif', 'honoraires_syndic_annuel_centimes': '0'})
    assert _lire(db_test, 'syndics', 'id_syndic', ident, 'honoraires_syndic_annuel_centimes') == 0

def _artisan(db, note=125):
    sql(db, "INSERT INTO artisans (id_artisan, nom, metier, note_perso) VALUES ('ART-H4', 'Artisan fictif', '', ?)", (note,))
    return 'ART-H4'

def test_p14_artisan_la_note_vide_devient_null_et_les_pages_se_lisent(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _artisan(db_test)
    app_test.post(f'/artisans/{ident}/modifier', data={'nom': 'Artisan fictif', 'note_perso': ''})
    assert _lire(db_test, 'artisans', 'id_artisan', ident, 'note_perso') is None
    assert app_test.get('/artisans').status_code == 200
    assert app_test.get(f'/artisans/{ident}/modifier').status_code == 200

def test_p14_artisan_une_note_zero_saisie_reste_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _artisan(db_test)
    app_test.post(f'/artisans/{ident}/modifier', data={'nom': 'Artisan fictif', 'note_perso': '0'})
    assert _lire(db_test, 'artisans', 'id_artisan', ident, 'note_perso') == 0

def _sinistre(db):
    sql(db, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI fictive', 0)", (SOC,))
    sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, statut_bien, surface_m2, archive) "
            "VALUES ('BIEN-H4', ?, 'Adresse fictive', 'Loué', 45.0, 0)", (SOC,))
    sql(db, "INSERT INTO sinistres (id_sinistre, id_bien, date_sinistre, nature, statut, montant_estime, montant_indemnise) "
            "VALUES ('SIN-H4', 'BIEN-H4', '2025-03-01', 'Dégât des eaux', 'Déclaré', 125, 125)")
    return 'SIN-H4'

def test_p14_sinistre_les_montants_vides_deviennent_null_et_les_pages_se_lisent(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _sinistre(db_test)
    app_test.post(f'/sinistres/{ident}/modifier', data={'montant_estime': '', 'montant_indemnise': ''})
    assert _lire(db_test, 'sinistres', 'id_sinistre', ident, 'montant_estime') is None
    assert _lire(db_test, 'sinistres', 'id_sinistre', ident, 'montant_indemnise') is None
    assert app_test.get('/sinistres').status_code == 200
    assert app_test.get(f'/sinistres/{ident}/modifier').status_code == 200

def test_p14_sinistre_un_zero_saisi_reste_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _sinistre(db_test)
    app_test.post(f'/sinistres/{ident}/modifier', data={'montant_estime': '0', 'montant_indemnise': '0'})
    assert _lire(db_test, 'sinistres', 'id_sinistre', ident, 'montant_estime') == 0
    assert _lire(db_test, 'sinistres', 'id_sinistre', ident, 'montant_indemnise') == 0

COLONNES_BIEN_NULL = ('loyer_hc_base', 'charges_base', 'frais_gestion_pct', 'loyer_reference', 'complement_loyer',
                      'gestionnaire_loyer_garanti', 'taux_tva')

def _bien_connu(db):
    from tests.ir4_outils import bien, societe
    societe(db, SOC)
    bien(db, 'BIEN-H4', SOC, 'Appartement', 'Loué')
    sql(db, "UPDATE biens SET loyer_hc_base = 125, charges_base = 125, frais_gestion_pct = 12.5, loyer_reference = 125, "
            "complement_loyer = 125, gestionnaire_commission_pct = 12.5, gestionnaire_loyer_garanti = 125, taux_tva = 12.5 "
            "WHERE id_bien = 'BIEN-H4'")
    return 'BIEN-H4'

def test_p14_bien_les_champs_vides_deviennent_null_et_les_pages_se_lisent(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.ir4_outils import fiche_poster
    ident = _bien_connu(db_test)
    vides = {colonne: '' for colonne in COLONNES_BIEN_NULL}
    fiche_poster(app_test, ident, **vides)
    for colonne in COLONNES_BIEN_NULL:
        assert _lire(db_test, 'biens', 'id_bien', ident, colonne) is None, colonne
    assert app_test.get('/biens').status_code == 200
    assert app_test.get(f'/biens/{ident}/modifier').status_code == 200

def test_p14_bien_un_zero_saisi_reste_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.ir4_outils import fiche_poster
    ident = _bien_connu(db_test)
    fiche_poster(app_test, ident, **{colonne: '0' for colonne in COLONNES_BIEN_NULL})
    for colonne in COLONNES_BIEN_NULL:
        assert _lire(db_test, 'biens', 'id_bien', ident, colonne) == 0, colonne

def test_p14_bien_la_commission_videe_est_refusee_car_l_historique_ne_lit_pas_null(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.ir4_outils import fiche_poster
    ident = _bien_connu(db_test)
    reponse = fiche_poster(app_test, ident, gestionnaire_commission_pct='')
    visible = _visible(app_test, reponse)
    assert "Le champ « Commission (%) » est déjà renseigné" in visible and "Rien n'a été enregistré" in visible
    assert _lire(db_test, 'biens', 'id_bien', ident, 'gestionnaire_commission_pct') == 12.5
    assert _lire(db_test, 'biens', 'id_bien', ident, 'loyer_hc_base') == 125

def test_p14_bien_la_commission_deja_nulle_reste_nulle_et_un_zero_saisi_s_ecrit(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.ir4_outils import fiche_poster
    ident = _bien_connu(db_test)
    sql(db_test, "UPDATE biens SET gestionnaire_commission_pct = NULL WHERE id_bien = ?", (ident,))
    fiche_poster(app_test, ident, gestionnaire_commission_pct='')
    assert _lire(db_test, 'biens', 'id_bien', ident, 'gestionnaire_commission_pct') is None
    fiche_poster(app_test, ident, gestionnaire_commission_pct='0')
    assert _lire(db_test, 'biens', 'id_bien', ident, 'gestionnaire_commission_pct') == 0

def test_p14_bien_a_la_creation_le_champ_vide_garde_son_comportement(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import AUCUNE, nul_conserve
    assert nul_conserve({'loyer_hc_base': ''}, 'loyer_hc_base', AUCUNE, 0) == 0
    assert nul_conserve({'loyer_hc_base': ''}, 'loyer_hc_base', None, 0) == 0

def test_lecteurs_le_preavis_null_ne_leve_pas():
    """Documentation retirée de la version publique."""
    from datetime import date
    from db.fournisseurs import evaluer_alerte_contrat
    jour = date(2026, 3, 1)
    assert evaluer_alerte_contrat('2026-03-10', None, jour) == evaluer_alerte_contrat('2026-03-10', 0, jour)

def test_lecteurs_le_preavis_null_d_un_contrat_s_affiche(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_contrat, id_fournisseur = _contrat(db_test)
    sql(db_test, "UPDATE contrats_fournisseurs SET preavis_jours = NULL, montant_annuel_cents = NULL WHERE id_contrat = ?",
        (id_contrat,))
    assert app_test.get('/fournisseurs').status_code == 200
    assert app_test.get(f'/fournisseurs/contrats/{id_contrat}/modifier').status_code == 200

def test_lecteurs_le_taux_de_tva_null_d_un_bien_ne_leve_pas():
    """Documentation retirée de la version publique."""
    from db.fiscal.amortissements import base_des_travaux
    from db.fiscal.tva_etat_bien import etat_tva_bien
    assert base_des_travaux(True, None) == base_des_travaux(True, 0) == 'TTC'
    assert etat_tva_bien(True, None, 'habitation_nu', 0, '', False) == etat_tva_bien(True, 0, 'habitation_nu', 0, '', False)

def _enregistrer_associe(app_test, **champs):
    donnees = {'nom_complet': 'Associé fictif', 'qualite': 'Associe', 'statut': 'Actif'}
    donnees.update(champs)
    return app_test.post(f'/societes/{SOC}/associes/enregistrer', data=donnees)

def _societe_h4(db):
    from tests.ir4_outils import societe
    societe(db, SOC)

@pytest.mark.parametrize('saisie', ['douze', '1e2', '1_5', '-5', '12,5', 'inf'])
def test_p15_nb_parts_illisible_est_refuse_en_nommant_le_champ_et_rien_n_est_ecrit(app_test, db_test, saisie):
    """Documentation retirée de la version publique."""
    _societe_h4(db_test)
    avant = sql(db_test, "SELECT COUNT(*) FROM associes WHERE id_societe = ?", (SOC,))[0][0]
    reponse = _enregistrer_associe(app_test, nb_parts=saisie)
    assert f"« {saisie} »" in _visible(app_test, reponse) and 'Nombre de parts' in _visible(app_test, reponse)
    assert sql(db_test, "SELECT COUNT(*) FROM associes WHERE id_societe = ?", (SOC,))[0][0] == avant

def test_p15_nb_parts_lisible_s_ecrit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe_h4(db_test)
    _enregistrer_associe(app_test, nb_parts='50')
    assert sql(db_test, "SELECT nb_parts FROM associes WHERE id_societe = ? AND nom_complet = 'Associé fictif'", (SOC,))[0][0] == 50

def test_p14_un_zero_en_base_renvoye_vide_par_l_ecran_reste_zero_sans_refus():
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import SaisieIllisible, nul_conserve
    assert nul_conserve({'c': ''}, 'c', {'c': 0}, 0, zero_affiche_vide=True) == 0
    assert nul_conserve({'c': ''}, 'c', {'c': 0.0}, 0.0, libelle='Commission (%)', null_accepte=False, zero_affiche_vide=True) == 0.0
    assert nul_conserve({'c': ''}, 'c', {'c': 0}, 0) is None
    assert nul_conserve({'c': ''}, 'c', {'c': 5}, 0, zero_affiche_vide=True) is None
    with pytest.raises(SaisieIllisible):
        nul_conserve({'c': ''}, 'c', {'c': 5}, 0, libelle='Commission (%)', null_accepte=False, zero_affiche_vide=True)

def test_p14_bien_enregistrer_sans_toucher_garde_les_zeros(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.ir4_outils import fiche_poster
    ident = _bien_connu(db_test)
    sql(db_test, "UPDATE biens SET loyer_reference = 0, complement_loyer = 0, gestionnaire_commission_pct = 0, "
                 "gestionnaire_loyer_garanti = 0, frais_gestion_pct = 0, taux_tva = 0 WHERE id_bien = ?", (ident,))
    reponse = fiche_poster(app_test, ident)
    assert reponse.status_code in (301, 302, 303)
    for colonne in ('loyer_reference', 'complement_loyer', 'gestionnaire_commission_pct', 'gestionnaire_loyer_garanti',
                    'frais_gestion_pct', 'taux_tva'):
        assert _lire(db_test, 'biens', 'id_bien', ident, colonne) == 0, colonne

def test_p14_sinistre_et_artisan_les_zeros_renvoyes_vides_restent_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _sinistre(db_test)
    sql(db_test, "UPDATE sinistres SET montant_estime = 0, montant_indemnise = 0 WHERE id_sinistre = ?", (ident,))
    app_test.post(f'/sinistres/{ident}/modifier', data={'montant_estime': '', 'montant_indemnise': ''})
    assert _lire(db_test, 'sinistres', 'id_sinistre', ident, 'montant_estime') == 0
    assert _lire(db_test, 'sinistres', 'id_sinistre', ident, 'montant_indemnise') == 0
    art = _artisan(db_test, note=0)
    app_test.post(f'/artisans/{art}/modifier', data={'nom': 'Artisan fictif', 'note_perso': ''})
    assert _lire(db_test, 'artisans', 'id_artisan', art, 'note_perso') == 0

def test_r2_bien_les_colonnes_nulles_restent_nulles_au_reenregistrement(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.ir4_outils import fiche_poster
    ident = _bien_connu(db_test)
    colonnes = COLONNES_BIEN_NULL + ('gestionnaire_commission_pct',)
    sql(db_test, "UPDATE biens SET " + ', '.join(f"{c} = NULL" for c in colonnes) + " WHERE id_bien = ?", (ident,))
    reponse = fiche_poster(app_test, ident)
    assert reponse.status_code in (301, 302, 303)
    for colonne in colonnes:
        assert _lire(db_test, 'biens', 'id_bien', ident, colonne) is None, colonne

def test_r2_sinistre_les_montants_nuls_restent_nuls_au_reenregistrement(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _sinistre(db_test)
    sql(db_test, "UPDATE sinistres SET montant_estime = NULL, montant_indemnise = NULL WHERE id_sinistre = ?", (ident,))
    app_test.post(f'/sinistres/{ident}/modifier', data={'montant_estime': '', 'montant_indemnise': ''})
    assert _lire(db_test, 'sinistres', 'id_sinistre', ident, 'montant_estime') is None
    assert _lire(db_test, 'sinistres', 'id_sinistre', ident, 'montant_indemnise') is None

def test_r2_artisan_la_note_nulle_reste_nulle_au_reenregistrement(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _artisan(db_test)
    sql(db_test, "UPDATE artisans SET note_perso = NULL WHERE id_artisan = ?", (ident,))
    app_test.post(f'/artisans/{ident}/modifier', data={'nom': 'Artisan fictif', 'note_perso': ''})
    assert _lire(db_test, 'artisans', 'id_artisan', ident, 'note_perso') is None

def _associe_existant(db, parts=125):
    _societe_h4(db)
    sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, qualite, nb_parts, statut) "
            "VALUES ('ASS-H4', ?, 'Associé fictif', 'Associe', ?, 'Actif')", (SOC, parts))
    return 'ASS-H4'

def _poster_associe(app_test, ident, **champs):
    donnees = {'id_associe': ident, 'nom_complet': 'Associé fictif', 'qualite': 'Associe', 'statut': 'Actif'}
    donnees.update(champs)
    return app_test.post(f'/societes/{SOC}/associes/enregistrer', data=donnees)

@pytest.mark.parametrize('parts_en_base', [125, 0, None])
def test_r3_associe_existant_le_nombre_de_parts_vide_est_refuse_en_nommant_le_champ(app_test, db_test, parts_en_base):
    """Documentation retirée de la version publique."""
    ident = _associe_existant(db_test, parts_en_base)
    reponse = _poster_associe(app_test, ident, nb_parts='')
    visible = _visible(app_test, reponse)
    assert 'Nombre de parts' in visible and "Rien n'a été enregistré" in visible
    assert _lire(db_test, 'associes', 'id_associe', ident, 'nb_parts') == parts_en_base

def test_r2_associe_existant_un_zero_saisi_reste_zero_et_une_valeur_s_ecrit(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _associe_existant(db_test)
    _poster_associe(app_test, ident, nb_parts='0')
    assert _lire(db_test, 'associes', 'id_associe', ident, 'nb_parts') == 0
    _poster_associe(app_test, ident, nb_parts='40')
    assert _lire(db_test, 'associes', 'id_associe', ident, 'nb_parts') == 40

def test_r2_associe_existant_un_nombre_illisible_laisse_les_125_parts(app_test, db_test):
    """Documentation retirée de la version publique."""
    ident = _associe_existant(db_test)
    reponse = _poster_associe(app_test, ident, nb_parts='douze')
    assert 'Nombre de parts' in _visible(app_test, reponse)
    assert _lire(db_test, 'associes', 'id_associe', ident, 'nb_parts') == 125

def test_r2_associe_nouveau_le_nombre_de_parts_vide_reste_zero(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe_h4(db_test)
    _poster_associe(app_test, '', nb_parts='')
    assert sql(db_test, "SELECT nb_parts FROM associes WHERE id_societe = ? AND nom_complet = 'Associé fictif'", (SOC,))[0][0] == 0
