"""Documentation retirée de la version publique."""
import pytest

from tests import test_sec_codeql_7f2 as t7f2

PLAFOND = 10 ** 12

SAISIES = [
    ('12,50', 1250), ('1 200', 120000), ('1 200', 120000), ('1 200', 120000), ('1.234,56', 123456),
    ('1,234.56', 123456), ('12.345.678,90', 1234567890), ('1,234,567.89', 123456789), ('-1.234,56', -123456),
    ('1,2.3', None), ('1.2,3', None), ('1,23.45', None), ('1234.567,89', None), ('1,234.56,7', None), ('1.234,56.7', None),
    ('1,234.5,6', None), ('12.5', 1250), ('0', 0), ('-5', -500), ('-5,25', -525), ('  7 ', 700),
    ('douze', None), ('1e2', None), ('1E2', None), ('1_5', None), ('inf', None), ('-inf', None), ('nan', None),
    ('+5', None), ('+5,25', None), ('1e20', None), ('.5', 50), ('5.', 500), ('--5', None), ('1,2,3', None),
    ('1.2.3', None), ('', None), ('   ', None), ('0x10', None), ('１２', None),
]
SAISIES_TEXTE = [saisie for saisie, _ in SAISIES]

@pytest.mark.parametrize('saisie,centimes', SAISIES)
def test_euros_to_cents_ou_none_lit_ou_refuse_chaque_forme(saisie, centimes):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    assert euros_to_cents_ou_none(saisie) == centimes

@pytest.mark.parametrize('valeur,centimes', [
    (12.5, 1250), (7, 700), (0, 0), (-3.25, -325),
    (None, None), (float('inf'), None), (float('-inf'), None), (float('nan'), None), (1e20, None), (10 ** 11, None),
])
def test_euros_to_cents_ou_none_valeurs_non_textuelles(valeur, centimes):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    assert euros_to_cents_ou_none(valeur) == centimes

def test_euros_to_cents_ou_none_borne_en_valeur_absolue():
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    assert euros_to_cents_ou_none('10000000000') == PLAFOND
    assert euros_to_cents_ou_none('-10000000000') == -PLAFOND
    assert euros_to_cents_ou_none('10000000000,01') is None
    assert euros_to_cents_ou_none('-10000000000,01') is None
    assert euros_to_cents_ou_none('99999999999999999999') is None

def test_la_borne_est_celle_de_l_indexation_commerciale():
    """Documentation retirée de la version publique."""
    import helpers
    from db import indexation_commerciale
    assert helpers.PLAFOND_MONTANT_CENTIMES == indexation_commerciale.PLAFOND_MONTANT_CENTIMES == PLAFOND

def test_euros_to_cents_ne_change_pas_son_contrat():
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents
    assert euros_to_cents('12,50') == 1250
    assert euros_to_cents('1 200') == 120000
    assert euros_to_cents('douze') == 0
    assert euros_to_cents('') == 0
    assert euros_to_cents(None) == 0
    assert euros_to_cents('inf') == 0

    assert euros_to_cents('1,2.3') == 1230
    assert euros_to_cents('1.234,56') == 123456

@pytest.mark.parametrize('saisie,centimes', SAISIES)
def test_to_float_tolerant_lit_les_memes_formes_que_le_lecteur_commun(saisie, centimes):
    """Documentation retirée de la version publique."""
    from services.validations_metier import to_float_tolerant
    lu = to_float_tolerant(saisie)
    if centimes is None:
        assert lu is None
    else:
        assert lu == pytest.approx(centimes / 100)

def test_to_float_tolerant_lit_les_milliers_au_point_et_a_la_virgule():
    """Documentation retirée de la version publique."""
    from services.validations_metier import to_float_tolerant
    assert to_float_tolerant('1.234,56') == pytest.approx(1234.56)
    assert to_float_tolerant('1,234.56') == pytest.approx(1234.56)
    assert to_float_tolerant('12,345.67') == pytest.approx(12345.67)

@pytest.mark.parametrize('saisie,attendu', [
    ('1234,56€', 1234.56), ('€ 1 234,56', 1234.56), ('900€', 900.0), ('€ 900', 900.0), ('-85,2', -85.2),
    ('12€34', None), ('€', None), ('abc€', None), ('12.34.56', None),
])
def test_to_float_tolerant_garde_le_retrait_des_symboles_monetaires(saisie, attendu):
    """Documentation retirée de la version publique."""
    from services.validations_metier import to_float_tolerant
    assert to_float_tolerant(saisie) == attendu

@pytest.mark.parametrize('valeur,attendu', [(1234, 1234.0), (12.5, 12.5), (True, None), (False, None), (None, None)])
def test_to_float_tolerant_valeurs_non_textuelles_inchangees(valeur, attendu):
    """Documentation retirée de la version publique."""
    from services.validations_metier import to_float_tolerant
    assert to_float_tolerant(valeur) == attendu

REFUSEES = ['1e3', '1_000', '+5', 'nan']
HORS_BORNE = ['1e20', '100000000000']

@pytest.mark.parametrize('saisie', REFUSEES + HORS_BORNE)
def test_depense_ajouter_refuse_une_forme_non_lue_sans_rien_ecrire(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    t7f2._preparer_route_depenses(monkeypatch)
    libelle = 'Libelle refus 7h3 ajout'
    reponse = app_test.post('/depenses/ajouter', data=dict(t7f2.DONNEES_DEPENSE, montant=saisie, libelle=libelle))
    assert reponse.status_code < 500
    assert t7f2._texte_montant_illisible(saisie) in t7f2._corps(reponse)
    assert t7f2._montant_en_base(libelle) is None

@pytest.mark.parametrize('saisie', REFUSEES + HORS_BORNE)
def test_depense_modifier_refuse_une_forme_non_lue_sans_rien_ecrire(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    t7f2._inserer_depense()
    t7f2._preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/DEP-FICTIVE/modifier', data=dict(t7f2.DONNEES_DEPENSE, montant=saisie))
    assert reponse.status_code < 500
    assert t7f2._texte_montant_illisible(saisie) in t7f2._corps(reponse) + ' '.join(t7f2._annonces(app_test))
    assert t7f2._montant_en_base() == 1000

@pytest.mark.parametrize('saisie', REFUSEES + HORS_BORNE)
def test_documents_ajouter_refuse_une_forme_non_lue_sans_rien_ecrire(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    numero = 'NUM-7H3-REFUS'
    reponse = t7f2._poster_ajout_document(app_test, monkeypatch, {'montant_euros': saisie, 'numero_piece': numero})
    assert reponse.status_code == 400
    assert t7f2._texte_montant_illisible(saisie) in t7f2._corps(reponse)
    assert t7f2._centimes_du_document(numero) is None

@pytest.mark.parametrize('saisie', REFUSEES + HORS_BORNE)
def test_documents_modifier_refuse_une_forme_non_lue(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    reponse = t7f2._poster_modification_document(app_test, monkeypatch, {'montant_euros': saisie})
    assert reponse.status_code == 400
    assert t7f2._texte_montant_illisible(saisie) in t7f2._corps(reponse)

def test_depense_ajouter_lit_encore_un_montant_lisible(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    t7f2._preparer_route_depenses(monkeypatch)
    app_test.post('/depenses/ajouter', data=dict(t7f2.DONNEES_DEPENSE, montant='12,50', libelle='Libelle lu 7h3 a'))
    app_test.post('/depenses/ajouter', data=dict(t7f2.DONNEES_DEPENSE, montant='1 200', libelle='Libelle lu 7h3 b'))
    assert t7f2._montant_en_base('Libelle lu 7h3 a') == 1250
    assert t7f2._montant_en_base('Libelle lu 7h3 b') == 120000

def _texte_import_illisible(saisie):
    return (f"Montant illisible : « {saisie} » n'est pas un montant en euros ; saisissez par exemple 123,45, "
            "ou laissez le champ vide.")

def _poster_sauvegarde_import(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    appels = []

    def _ecriture(payload, **kwargs):
        appels.append(kwargs)
        return 'DOC-FICTIF'

    monkeypatch.setattr('routes.documents_import._executer_ecriture_document_import', _ecriture)
    reponse = t7f2._sauvegarder_import(app_test, monkeypatch, donnees_en_plus={'montant_euros': saisie})
    return reponse, appels

@pytest.mark.parametrize('saisie', ['douze', '1e2', '1_5', 'inf', 'nan', '+5', '1e20', '100000000000'])
def test_importer_sauvegarder_refuse_un_montant_illisible_en_nommant_le_champ(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, saisie)
    assert reponse.status_code < 500
    assert _texte_import_illisible(saisie) in t7f2._corps(reponse)
    assert appels == []

@pytest.mark.parametrize('saisie,centimes', [('12,50', 1250), ('1 200', 120000), ('1.234,56', 123456)])
def test_importer_sauvegarder_ecrit_un_montant_lisible_en_centimes(app_test, monkeypatch, saisie, centimes):
    """Documentation retirée de la version publique."""
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, saisie)
    assert [appel['montant_cents'] for appel in appels] == [centimes]

def test_importer_sauvegarder_montant_vide_reste_sans_montant(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, '')
    assert [appel['montant_cents'] for appel in appels] == [None]
    assert 'Montant illisible' not in t7f2._corps(reponse)

def test_le_chemin_automatique_de_l_import_garde_none_avec_son_avertissement():
    """Documentation retirée de la version publique."""
    source = (t7f2.APP / 'routes' / 'documents_import.py').read_text(encoding='utf-8')
    lignes = source.splitlines()
    debut = next(i for i, ligne in enumerate(lignes) if ligne.strip() == 'montant_cents_auto = None')
    bloc = '\n'.join(lignes[debut:debut + 14])
    assert 'refuser(' not in bloc and 'raise ' not in bloc and 'RefusMetier' not in bloc
    assert 'to_float_tolerant' in bloc and 'payload_ecriture_auto' not in bloc

MILLIERS_REFUSES = ['1,2.3', '1.2,3', '1,23.45']
MILLIERS_LUS = [('1.234,56', 123456), ('1,234.56', 123456), ('12.345.678,90', 1234567890)]

@pytest.mark.parametrize('saisie', MILLIERS_REFUSES)
def test_r2_milliers_mal_formes_refuses_par_les_deux_lecteurs_stricts(saisie):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    from services.validations_metier import to_float_tolerant
    assert euros_to_cents_ou_none(saisie) is None
    assert to_float_tolerant(saisie) is None

@pytest.mark.parametrize('saisie,centimes', MILLIERS_LUS)
def test_r2_milliers_bien_formes_lus_a_la_valeur_exacte(saisie, centimes):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    from services.validations_metier import to_float_tolerant
    assert euros_to_cents_ou_none(saisie) == centimes
    assert to_float_tolerant(saisie) == pytest.approx(centimes / 100)

@pytest.mark.parametrize('saisie', MILLIERS_REFUSES)
def test_r2_depense_ajouter_refuse_des_milliers_mal_formes(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    t7f2._preparer_route_depenses(monkeypatch)
    libelle = 'Libelle milliers 7h3 refus'
    reponse = app_test.post('/depenses/ajouter', data=dict(t7f2.DONNEES_DEPENSE, montant=saisie, libelle=libelle))
    assert reponse.status_code < 500 and t7f2._texte_montant_illisible(saisie) in t7f2._corps(reponse)
    assert t7f2._montant_en_base(libelle) is None

@pytest.mark.parametrize('saisie,centimes', MILLIERS_LUS)
def test_r2_documents_ajouter_ecrit_des_milliers_bien_formes(app_test, monkeypatch, saisie, centimes):
    """Documentation retirée de la version publique."""
    numero = f'NUM-7H3-M{centimes}'
    t7f2._poster_ajout_document(app_test, monkeypatch, {'montant_euros': saisie, 'numero_piece': numero})
    assert t7f2._centimes_du_document(numero) == centimes

@pytest.mark.parametrize('saisie', MILLIERS_REFUSES)
def test_r2_documents_ajouter_refuse_des_milliers_mal_formes(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    numero = 'NUM-7H3-MILLIERS-REFUS'
    reponse = t7f2._poster_ajout_document(app_test, monkeypatch, {'montant_euros': saisie, 'numero_piece': numero})
    assert reponse.status_code == 400 and t7f2._texte_montant_illisible(saisie) in t7f2._corps(reponse)
    assert t7f2._centimes_du_document(numero) is None

@pytest.mark.parametrize('saisie', MILLIERS_REFUSES)
def test_r2_importer_sauvegarder_refuse_des_milliers_mal_formes(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, saisie)
    assert reponse.status_code < 500 and _texte_import_illisible(saisie) in t7f2._corps(reponse) and appels == []

@pytest.mark.parametrize('saisie,centimes', MILLIERS_LUS)
def test_r2_importer_sauvegarder_ecrit_des_milliers_bien_formes(app_test, monkeypatch, saisie, centimes):
    """Documentation retirée de la version publique."""
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, saisie)
    assert [appel['montant_cents'] for appel in appels] == [centimes]

@pytest.mark.parametrize('saisie', ['1' + '0' * 400, '-1' + '0' * 400, '9' * 400])
def test_r2_to_float_refuse_un_nombre_demesure_qui_se_lit_infini(saisie):
    """Documentation retirée de la version publique."""
    from services.validations_metier import _to_float, to_float_tolerant
    assert to_float_tolerant(saisie) is None
    assert _to_float(saisie) is None

def test_r2_importer_sauvegarder_refuse_un_nombre_demesure(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    saisie = '1' + '0' * 400
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, saisie)
    assert reponse.status_code < 500 and appels == []
    assert "Montant illisible : « " + saisie[:40] + " » n'est pas un montant en euros" in t7f2._corps(reponse)

def test_r2_importer_sauvegarder_accepte_exactement_la_borne(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, '10000000000')
    assert [appel['montant_cents'] for appel in appels] == [PLAFOND]

def test_r2_importer_sauvegarder_refuse_un_centime_de_plus_que_la_borne(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, '10000000000,01')
    assert appels == [] and _texte_import_illisible('10000000000,01') in t7f2._corps(reponse)

def test_r2_importer_sauvegarder_borne_symetrique_en_negatif(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse, appels = _poster_sauvegarde_import(app_test, monkeypatch, '-10000000000,01')
    assert appels == [] and _texte_import_illisible('-10000000000,01') in t7f2._corps(reponse)
