"""Documentation retirée de la version publique."""
import pytest

from tests.test_ca2a_r2_gardes_ecran import (   # noqa: F401  (fixtures et aides importées nommément)
    B2, BIEN, MSG_SOC_LOCATAIRES, SOC, SOC2, classeur, client, ecrire, importer, motifs, par_la_route, poster_bien, semer_locataire,
    sql, texte, une,
)

MSG_G7 = ("Ce bien est le logement principal de G-A, G-B : changer sa société rendrait ces rattachements sans effet. "
          "Détachez-les d'abord.")

def _msg_g8(valeur):
    return (f"Ce bien est rattaché à {valeur} : changer sa société rendrait ce rattachement sans effet. "
            "Videz d'abord le champ « Rattaché à ».")

def _bien(client, id_bien, societe=SOC, rattache=None):
    ecrire(client, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive, "
                   "id_bien_principal) VALUES (?, ?, '3 rue Annexe', 20.0, 'Vide', 0, ?)", (id_bien, societe, rattache))

def _poser(client, id_bien, valeur):
    ecrire(client, "UPDATE biens SET id_bien_principal = ? WHERE id_bien = ?", (valeur, id_bien))

def _societe_de(client, id_bien):
    return une(client, "SELECT id_societe AS s FROM biens WHERE id_bien = ?", (id_bien,))['s']

def _par_import(client, tmp_path, id_bien, societe=SOC2):
    return importer(classeur(tmp_path / 'g.xlsx', T_Biens=(['ID_Bien', 'ID_Societe'], [[id_bien, societe]])))

def _semer_g7(client):
    _bien(client, 'G-A', rattache=BIEN)
    _bien(client, 'G-B', rattache=BIEN)

def test_c21_g7_refus_par_la_fiche(client):
    _semer_g7(client)
    avant = sql(client, "SELECT * FROM biens ORDER BY id_bien")
    reponse = poster_bien(client, BIEN, id_societe=SOC2)
    assert reponse.status_code == 200 and MSG_G7 in texte(reponse)
    assert sql(client, "SELECT * FROM biens ORDER BY id_bien") == avant

def test_c21_g7_refus_par_l_import_meme_message(client, tmp_path):
    _semer_g7(client)
    avant = sql(client, "SELECT * FROM biens ORDER BY id_bien")
    resultat = _par_import(client, tmp_path, BIEN)
    assert resultat['stats']['biens_refusees'] == 1 and MSG_G7 in motifs(resultat)
    assert sql(client, "SELECT * FROM biens ORDER BY id_bien") == avant

def test_c21_g7_refus_par_la_vraie_route_d_import_apercu_puis_confirmation(client, tmp_path):
    _semer_g7(client)
    chemin = classeur(tmp_path / 'route.xlsx', T_Biens=(['ID_Bien', 'ID_Societe'], [[BIEN, SOC2]]))
    apercu, _compte_rendu, _ = par_la_route(client, chemin)
    assert MSG_G7 in apercu
    assert _societe_de(client, BIEN) == SOC

def test_c21_g8_refus_par_la_fiche_champ_absent_valeur_stockee(client):
    _bien(client, 'G-B', rattache=BIEN)
    reponse = poster_bien(client, 'G-B', id_societe=SOC2)
    assert reponse.status_code == 200 and _msg_g8(BIEN) in texte(reponse)
    assert _societe_de(client, 'G-B') == SOC

def test_c21_g8_refus_par_la_fiche_champ_pose_non_vide_nomme_la_valeur_postee(client):
    _bien(client, 'G-B', rattache=BIEN)
    reponse = poster_bien(client, 'G-B', id_societe=SOC2, id_bien_principal=BIEN)
    assert reponse.status_code == 200 and _msg_g8(BIEN) in texte(reponse)
    assert _societe_de(client, 'G-B') == SOC

def test_c21_g8_refus_par_l_import_meme_message(client, tmp_path):
    _bien(client, 'G-B', rattache=BIEN)
    resultat = _par_import(client, tmp_path, 'G-B')
    assert resultat['stats']['biens_refusees'] == 1 and _msg_g8(BIEN) in motifs(resultat)
    assert _societe_de(client, 'G-B') == SOC

def test_c21_g8_fiche_seule_champ_vide_et_societe_changee_dans_le_meme_envoi_est_accepte(client):
    _bien(client, 'G-B', rattache=BIEN)
    assert poster_bien(client, 'G-B', id_societe=SOC2, id_bien_principal='').status_code == 302
    assert une(client, "SELECT id_societe AS s, id_bien_principal AS p FROM biens WHERE id_bien = 'G-B'") == {'s': SOC2, 'p': None}

@pytest.mark.parametrize('valeur', ['', ' ', '\t'])
@pytest.mark.parametrize('voie', ['route', 'import'])
def test_c21_une_valeur_vide_plantee_n_est_pas_un_rattachement_les_deux_voies_acceptent(client, tmp_path, voie, valeur):
    _poser(client, BIEN, valeur)
    if voie == 'route':
        assert poster_bien(client, BIEN, id_societe=SOC2).status_code == 302
    else:
        resultat = _par_import(client, tmp_path, BIEN)
        assert resultat['stats']['biens_a_modifier'] == 1 and not resultat['erreurs']
    assert _societe_de(client, BIEN) == SOC2

@pytest.mark.parametrize('voie', ['route', 'import'])
def test_c21_valeur_stockee_sans_effet_g8_joue_et_nomme_la_valeur(client, tmp_path, voie):
    _poser(client, BIEN, 'AILLEURS')
    if voie == 'route':
        reponse = poster_bien(client, BIEN, id_societe=SOC2)
        assert reponse.status_code == 200 and _msg_g8('AILLEURS') in texte(reponse)
    else:
        resultat = _par_import(client, tmp_path, BIEN)
        assert resultat['stats']['biens_refusees'] == 1 and _msg_g8('AILLEURS') in motifs(resultat)
    assert _societe_de(client, BIEN) == SOC

@pytest.mark.parametrize('voie', ['route', 'import'])
def test_c21_ni_principal_ni_rattache_est_accepte(client, tmp_path, voie):
    if voie == 'route':
        assert poster_bien(client, BIEN, id_societe=SOC2).status_code == 302
    else:
        assert not _par_import(client, tmp_path, BIEN)['erreurs']
    assert _societe_de(client, BIEN) == SOC2

@pytest.mark.parametrize('voie', ['route', 'import'])
def test_c21_des_rattachements_deja_sans_effet_ne_bloquent_pas_g7(client, tmp_path, voie):
    """Documentation retirée de la version publique."""
    _bien(client, 'G-A', societe=SOC2, rattache=BIEN)
    if voie == 'route':
        assert poster_bien(client, BIEN, id_societe=SOC2).status_code == 302
    else:
        assert not _par_import(client, tmp_path, BIEN)['erreurs']
    assert _societe_de(client, BIEN) == SOC2

@pytest.mark.parametrize('voie', ['route', 'import'])
def test_c21_un_principal_qui_a_aussi_des_locataires_actifs_recoit_le_refus_existant(client, tmp_path, voie):
    _semer_g7(client)
    semer_locataire(client, 'L-SOC')
    if voie == 'route':
        reponse = poster_bien(client, BIEN, id_societe=SOC2)
        assert MSG_SOC_LOCATAIRES in texte(reponse) and MSG_G7 not in texte(reponse)
    else:
        resultat = _par_import(client, tmp_path, BIEN)
        assert MSG_SOC_LOCATAIRES in motifs(resultat) and MSG_G7 not in motifs(resultat)
    assert _societe_de(client, BIEN) == SOC
