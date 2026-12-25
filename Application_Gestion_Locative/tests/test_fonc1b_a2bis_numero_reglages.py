"""Documentation retirée de la version publique."""
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent

@pytest.mark.parametrize('mois', range(1, 13))
def test_mensuel_les_douze_mois(mois):
    from db.quittances_presentation import numero_affiche
    m = f'2026-{mois:02d}'
    assert numero_affiche(f'Q-{m}-12', 12, mois=m) == f'Q-2026-{mois:02d}-L12'

@pytest.mark.parametrize('trimestre', [1, 2, 3, 4])
def test_trimestriel_les_quatre_trimestres(trimestre):
    from db.quittances_presentation import numero_affiche
    assert numero_affiche(None, 12, annee=2026, trimestre=trimestre) == f'Q-2026-T{trimestre}-L12'

@pytest.mark.parametrize('id_locataire, attendu', [(7, 'Q-2027-05-L7'), (12, 'Q-2027-05-L12'), (1234, 'Q-2027-05-L1234')])
def test_identifiant_a_un_ou_plusieurs_chiffres(id_locataire, attendu):
    from db.quittances_presentation import numero_affiche
    assert numero_affiche('Q-2027-05-x', id_locataire, mois='2027-05') == attendu

def test_identifiant_en_texte_comme_en_entier():
    from db.quittances_presentation import numero_affiche
    assert numero_affiche('Q-2026-03-9', '9', mois='2026-03') == numero_affiche('Q-2026-03-9', 9, mois='2026-03') == 'Q-2026-03-L9'

def test_numero_stocke_annule_garde_ann_devant():
    from db.quittances_presentation import numero_affiche
    assert numero_affiche('ANN-Q-2026-03-12', 12, mois='2026-03') == 'ANN-Q-2026-03-L12'

def test_numero_stocke_vide_n_affiche_rien():
    from db.quittances_presentation import numero_affiche
    assert numero_affiche('', 12, mois='2026-03') == ''
    assert numero_affiche('   ', 12, mois='2026-03') == ''

def test_sans_periode_exploitable_n_affiche_rien():
    from db.quittances_presentation import numero_affiche
    assert numero_affiche('Q-x', 12) == ''
    assert numero_affiche('Q-x', 12, mois='') == ''

def test_un_recu_porte_le_numero_de_son_echeance():

    from db.quittances_presentation import numero_affiche_flux
    flux = {'numero_quittance': 'Q-2026-04-12', 'id_locataire': 12, 'mois_facturation': '2026-04',
            'document_paiement': {'code': 'recu_partiel'}}
    quittance = dict(flux, document_paiement={'code': 'quittance'})
    assert numero_affiche_flux(flux) == numero_affiche_flux(quittance) == 'Q-2026-04-L12'

def test_flux_sans_numero_stocke_n_affiche_rien():
    from db.quittances_presentation import numero_affiche_flux
    assert numero_affiche_flux({'numero_quittance': '', 'id_locataire': 12, 'mois_facturation': '2026-04'}) == ''
    assert numero_affiche_flux({'numero_quittance': None, 'id_locataire': 12, 'mois_facturation': '2026-04'}) == ''
    assert numero_affiche_flux({'id_locataire': 12, 'mois_facturation': '2026-04'}) == ''

def test_flux_annule():
    from db.quittances_presentation import numero_affiche_flux
    assert numero_affiche_flux({'numero_quittance': 'ANN-Q-2026-04-12', 'id_locataire': 12,
                                'mois_facturation': '2026-04'}) == 'ANN-Q-2026-04-L12'

def test_numero_trimestre_du_locataire():
    from db.quittances_presentation import numero_affiche_trimestre
    assert numero_affiche_trimestre(12, 2026, 1) == 'Q-2026-T1-L12'

def _source(chemin):
    return (RACINE / chemin).read_text(encoding='utf-8')

def test_le_filtre_et_le_global_sont_enregistres(app_test):
    env = app_test.application.jinja_env if hasattr(app_test, 'application') else app_test.jinja_env
    assert 'numero_affiche_flux' in env.filters
    assert 'numero_affiche_trimestre' in env.globals

@pytest.mark.parametrize('gabarit', ['templates/quittance_pdf.html', 'templates/quittance_apercu.html',
                                     'templates/_comptabilite_bien_contenu.html'])
def test_les_gabarits_de_flux_n_impriment_plus_la_colonne_stockee(gabarit):
    source = _source(gabarit)
    assert 'numero_affiche_flux' in source
    assert not re.search(r"\{[{%][^}]*numero_quittance", source)

def test_le_gabarit_trimestriel_montre_le_numero_affiche_et_non_qtrim():
    source = _source('templates/quittance_trimestrielle.html')
    assert 'QTrim-' not in source
    assert 'numero_affiche_trimestre' in source

def test_la_liste_des_quittances_passe_par_la_fonction():
    source = _source('db/loyers.py')
    assert "q.get('numero_quittance') or q.get('id_transaction'" not in source
    assert "'libelle_numero':    numero_affiche_flux(q)" in source

def test_aucune_ecriture_de_numero_quittance_n_a_change():

    source = _source('db/loyers.py')
    assert re.search(r'id_t\s+= f"Q-\{mois\}-\{loc\[\'id_locataire\'\]\}"', source)

def test_qr_clef_absente_defaut_decoche(app_test, db_test):
    from db.quittances_presentation import reglage_quittance_qr
    assert reglage_quittance_qr('S1') is False
    assert reglage_quittance_qr(None) is False

def test_disposition_clef_absente_defaut_cote_a_cote(app_test, db_test):
    from db.quittances_presentation import reglage_quittance_disposition
    assert reglage_quittance_disposition('S1') == 'cote_a_cote'

def test_qr_valeurs(app_test, db_test):
    from database import set_parametre
    from db.quittances_presentation import reglage_quittance_qr
    set_parametre('quittance_qr', '1', 'S1')
    assert reglage_quittance_qr('S1') is True
    set_parametre('quittance_qr', '0', 'S1')
    assert reglage_quittance_qr('S1') is False

def test_disposition_valeurs(app_test, db_test):
    from database import set_parametre
    from db.quittances_presentation import reglage_quittance_disposition
    set_parametre('quittance_disposition', 'fenetre', 'S1')
    assert reglage_quittance_disposition('S1') == 'fenetre'
    set_parametre('quittance_disposition', 'cote_a_cote', 'S1')
    assert reglage_quittance_disposition('S1') == 'cote_a_cote'

def test_la_valeur_d_une_societe_ne_touche_pas_l_autre(app_test, db_test):
    from database import set_parametre
    from db.quittances_presentation import reglage_quittance_disposition, reglage_quittance_qr
    set_parametre('quittance_qr', '1', 'S1')
    set_parametre('quittance_disposition', 'fenetre', 'S1')
    assert reglage_quittance_qr('S2') is False
    assert reglage_quittance_disposition('S2') == 'cote_a_cote'
    assert reglage_quittance_qr('S1') is True
    assert reglage_quittance_disposition('S1') == 'fenetre'

@pytest.mark.parametrize('valeur', ['', 'oui', '2', 'FENETRE ', 'autre', None])
def test_valeur_inconnue_rend_le_defaut(app_test, db_test, valeur):
    from database import set_parametre
    from db.quittances_presentation import reglage_quittance_disposition, reglage_quittance_qr
    set_parametre('quittance_qr', valeur if valeur is not None else '', 'S1')
    set_parametre('quittance_disposition', valeur if valeur is not None else '', 'S1')
    assert reglage_quittance_disposition('S1') == 'cote_a_cote'
    assert reglage_quittance_qr('S1') is False
