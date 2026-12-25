"""Documentation retirée de la version publique."""
import html
import re

import pytest

LOYER_HC, CHARGES = 61231, 3400

def _texte(sortie):
    return re.sub(r'\s+', ' ', sortie)

def _flux_dicts(flux):
    """Documentation retirée de la version publique."""
    return [{'id_transaction': i, 'mois_facturation': m, 'loyer_hc_appele': LOYER_HC, 'charges_appelees': CHARGES,
             'total_encaisse_reel': enc, 'date_encaissement': date,
             'taux_tva_pdm': None, 'tva_appelee': 0}
            for i, m, enc, date in flux]

def _rendre_mensuel(app_test, monkeypatch, flux, id_flux, ouverture=0):
    """Documentation retirée de la version publique."""
    from flask import render_template
    from db import quittances_presentation as presentation
    from db.ventilation_loyers import document_du_mois, ventiler_paiements
    monkeypatch.setattr(presentation, 'regularisations_a_imprimer', lambda *a, **k: [])
    ventilation = ventiler_paiements(_flux_dicts(flux), ouverture)
    document = document_du_mois(ventilation, id_flux)
    ligne = document['ligne']
    document = presentation.avec_presentation_mensuelle(
        {**document, 'libelle_provisions': '', 'identifiant_fiscal_local': ''}, 12, ventilation)
    t = {'id_transaction': id_flux, 'id_locataire': 12, 'mois_facturation': ligne.mois, 'numero_quittance': f'Q-{ligne.mois}-12',
         'date_encaissement': ligne.date_encaissement, 'loyer_hc_appele': LOYER_HC, 'charges_appelees': CHARGES,
         'nom_societe': 'SCI Exemple', 'forme_juridique': 'Société civile immobilière', 'capital_social': 100000,
         'adresse_siege': "1 rue de l'Exemple, 99999 Ville-Exemple", 'rcs': '', 'greffe': 'Exempleville',
         'representant_legal': 'M. A.B.', 'siret': '99999999999999', 'identite_complete': 'Mme C.D.',
         'email_contact': 'locataire@example.invalid', 'adresse_complete': '2 rue du Modèle, 99999 Ville-Exemple',
         'type_lot': 'Appartement', 'regime_location': 'Nu', 'surface_m2': 42, 'dpe_classe': 'D', 'zone_tendue': 1,
         'irl_date_revision': '2026-01-01', 'irl_valeur': 143.86, 'irl_trimestre': 'T3 2025', 'document_paiement': document}
    app = app_test.application if hasattr(app_test, 'application') else app_test
    with app.test_request_context():
        sortie = render_template('quittance_pdf.html', t=t, today='01/06/2026', qr_base64=None, code_verification='')
    return _texte(html.unescape(sortie))

def _rendre_trimestriel(app_test, flux, annee=2026, trimestre=1):
    """Documentation retirée de la version publique."""
    from flask import render_template
    from db.quittances_presentation import avec_presentation_trimestrielle, mois_du_trimestre
    from db.ventilation_loyers import document_de_periode, ventiler_paiements
    ventilation = ventiler_paiements(_flux_dicts(flux), 0)
    document = document_de_periode(ventilation, list(mois_du_trimestre(annee, trimestre)))
    document = {'remises': [], 'versement_ouverture': 0, 'mention_imputation': '', 'remboursements': [], **document,
                'libelle_provisions': 'Provision pour charges', 'identifiant_fiscal_local': ''}
    rangees = [{'mois': m.mois, 'hors_bail': False, 'ligne': m, 'jours': ''} for m in document['lignes']]
    data = {'lignes': document['lignes'], 'document': document, 'label': f'{trimestre}T{annee % 100:02d}', 'mois_sans_loyer': [],
            'mention_debut_bail': '', 'mention_fin_bail': '', 'lignes_trimestre': rangees, 'annee': annee, 'trimestre': trimestre}
    data = avec_presentation_trimestrielle(data, ventilation, annee, trimestre)
    loc = {'id_locataire': 12, 'id_societe': 'S1', 'nom_societe': 'SCI Exemple', 'forme_juridique': 'Société civile immobilière',
           'capital_social': 100000, 'adresse_siege': "1 rue de l'Exemple, 99999 Ville-Exemple", 'rcs': '', 'greffe': 'Exempleville',
           'representant_legal': 'M. A.B.', 'identite_complete': 'Mme C.D.', 'co_titulaire_nom': '',
           'adresse_complete': '2 rue du Modèle, 99999 Ville-Exemple', 'type_lot': 'Appartement', 'numero_lot': '2',
           'irl_valeur': 143.86}
    app = app_test.application if hasattr(app_test, 'application') else app_test
    with app.test_request_context():
        sortie = render_template('quittance_trimestrielle.html', loc=loc, data=data, today='01/06/2026', qr_base64=None,
                                 code_verification='', mode_pdf=True)
    return _texte(html.unescape(sortie))

def _cas_versement_tardif(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F1', '2026-01', 30000, '2026-01-05'), ('F2', '2026-02', 34631, '2026-02-10')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F1')
    assert '>Quittance de loyer de janvier 2026</td>' in sortie, 'janvier doit être une quittance (mois soldé par le versement de février)'
    assert 'Soldé le 10/02/2026' in sortie, 'quittance de janvier : « Soldé le 10/02/2026 » attendu (date de l\'encaissement qui solde)'
    assert 'Payé le' not in sortie, 'quittance de janvier : « Payé le » ne doit plus être imprimé'
    assert '05/01/2026' not in sortie, 'quittance de janvier : la date du versement propre (05/01/2026) ne doit pas être imprimée'

def _cas_mensuel_a_l_heure(app_test, monkeypatch):
    sortie = _rendre_mensuel(app_test, monkeypatch, [('F1', '2026-01', 64631, '2026-01-05')], 'F1')
    assert 'Soldé le 05/01/2026' in sortie, 'quittance payée à l\'heure : « Soldé le 05/01/2026 » attendu'
    assert 'Payé le' not in sortie, 'quittance payée à l\'heure : « Payé le » ne doit plus être imprimé'
    assert 'Dernier versement le' not in sortie, 'une quittance n\'imprime pas « Dernier versement le »'

def _cas_recu_mensuel_un_flux(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_mensuel(app_test, monkeypatch, [('F4', '2026-04', 34781, '2026-04-20')], 'F4')
    assert '>Reçu de paiement partiel d\'avril 2026</td>' in sortie, 'avril : reçu de paiement partiel attendu'
    assert 'Dernier versement le 20/04/2026' in sortie, 'reçu mensuel : « Dernier versement le 20/04/2026 » attendu'
    assert 'Soldé le' not in sortie and 'Payé le' not in sortie, 'reçu mensuel : ni « Soldé le » ni « Payé le »'

def _cas_recu_mensuel_deux_flux(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F3', '2026-03', 20000, '2026-04-05'), ('F4', '2026-04', 14781, '2026-04-20')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F3')
    assert '>Reçu de paiement partiel de mars 2026</td>' in sortie, 'mars : reçu de paiement partiel attendu'
    assert 'Dernier versement le 20/04/2026' in sortie, 'reçu mensuel de mars : « Dernier versement le 20/04/2026 » attendu (pas 05/04)'

def _cas_recu_trimestriel(app_test):
    """Documentation retirée de la version publique."""
    flux = [('F1', '2026-01', 20000, '2026-01-05'), ('F2', '2026-02', 14781, '2026-02-20'), ('F3', '2026-03', 0, '')]
    sortie = _rendre_trimestriel(app_test, flux)
    assert '>Reçu de paiement partiel du 1T26</td>' in sortie, 'T1 : reçu de paiement partiel attendu'
    assert 'Dernier versement le 20/02/2026' in sortie, 'reçu trimestriel : « Dernier versement le 20/02/2026 » attendu (pas 05/01)'
    assert 'Soldé le' not in sortie, 'reçu trimestriel : pas de « Soldé le »'

def test_quittance_mensuelle_versement_tardif_solde_le_date_du_solde(app_test, monkeypatch):
    _cas_versement_tardif(app_test, monkeypatch)

def test_quittance_mensuelle_payee_a_l_heure_solde_le_date_du_versement(app_test, monkeypatch):
    _cas_mensuel_a_l_heure(app_test, monkeypatch)

def test_recu_mensuel_dernier_versement_un_flux_deux_versements(app_test, monkeypatch):
    _cas_recu_mensuel_un_flux(app_test, monkeypatch)

def test_recu_mensuel_dernier_versement_pris_sur_un_autre_flux(app_test, monkeypatch):
    _cas_recu_mensuel_deux_flux(app_test, monkeypatch)

def test_recu_trimestriel_gagne_la_ligne_dernier_versement(app_test):
    _cas_recu_trimestriel(app_test)

def test_quittance_trimestrielle_garde_solde_le(app_test):
    flux = [('F1', '2026-01', 64631, '2026-01-05'), ('F2', '2026-02', 64631, '2026-02-05'), ('F3', '2026-03', 64631, '2026-03-23')]
    sortie = _rendre_trimestriel(app_test, flux)
    assert '>Quittance de loyer du 1T26</td>' in sortie, 'T1 soldé : quittance attendue'
    assert 'Soldé le 23/03/2026' in sortie, 'quittance trimestrielle : « Soldé le 23/03/2026 » inchangé'
    assert 'Dernier versement le' not in sortie and 'Payé le' not in sortie, 'quittance trimestrielle : ni « Dernier versement le » ni « Payé le »'

def test_aucun_paiement_aucune_ligne_de_date(app_test, monkeypatch):
    sortie = _rendre_trimestriel(app_test, [('F1', '2026-01', 0, ''), ('F2', '2026-02', 0, ''), ('F3', '2026-03', 0, '')])
    assert 'Soldé le' not in sortie and 'Dernier versement le' not in sortie, 'document « aucun » : aucune ligne de date'

def test_recu_de_versement_rien_impute_sur_le_mois_aucune_ligne_dernier_versement(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_mensuel(app_test, monkeypatch, [('F2', '2026-02', 50000, '2026-02-10')], 'F2', ouverture=100000)
    assert 'Quittance de loyer' not in sortie and 'Reçu' in sortie, 'février : un reçu (pas une quittance) attendu, rien imputé sur le mois'
    assert 'Dernier versement le' not in sortie, 'reçu de versement sans rien d\'imputé sur le mois : aucune ligne « Dernier versement le »'
    assert 'Aucun paiement reçu pour : février 2026.' in sortie, 'témoin positif : « Aucun paiement reçu pour : février 2026. » attendu'

def test_verrou_mutant_date_du_versement_propre(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation
    monkeypatch.setattr(presentation, 'date_solde_periode',
                        lambda document, ventilation=None, dernier_mois=None: presentation.date_jj_mm_aaaa(
                            document['ligne'].date_encaissement) if document.get('code') == 'quittance' else '')
    with pytest.raises(AssertionError) as erreur:
        _cas_versement_tardif(app_test, monkeypatch)
    print('MUTANT date du versement propre :', str(erreur.value).splitlines()[0])
    assert 'Soldé le 10/02/2026' in str(erreur.value)

@pytest.mark.parametrize('cas', ['mensuel', 'trimestriel'])
def test_verrou_mutant_premier_versement_au_lieu_du_dernier(app_test, monkeypatch, cas):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation

    def premier(document, ventilation=None, dernier_mois=None):
        if document.get('code') not in ('recu_partiel', 'recu_versement') or ventilation is None:
            return ''
        return presentation.date_jj_mm_aaaa(min(m.date_encaissement for m in ventilation.mois
                                                if m.date_encaissement and m.encaisse_rattache > 0))
    monkeypatch.setattr(presentation, 'date_dernier_versement_periode', premier)
    with pytest.raises(AssertionError) as erreur:
        if cas == 'mensuel':
            _cas_recu_mensuel_deux_flux(app_test, monkeypatch)
        else:
            _cas_recu_trimestriel(app_test)
    print('MUTANT premier versement (%s) :' % cas, str(erreur.value).splitlines()[0])
    assert 'Dernier versement le' in str(erreur.value)
