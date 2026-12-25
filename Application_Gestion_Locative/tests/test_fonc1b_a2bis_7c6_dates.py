"""Documentation retirée de la version publique."""
import dataclasses
import html
import re

import pytest

LOYER_HC, CHARGES = 61231, 3400

def _texte(sortie):
    return re.sub(r'\s+', ' ', sortie)

def _flux_dicts(flux):
    """Documentation retirée de la version publique."""
    sortie = []
    for t in flux:
        i, m, enc, date = t[:4]
        appel = t[4] if len(t) > 4 else None
        sortie.append({'id_transaction': i, 'mois_facturation': m,
                       'loyer_hc_appele': LOYER_HC if appel is None else appel,
                       'charges_appelees': CHARGES if appel is None else 0,
                       'total_encaisse_reel': enc, 'date_encaissement': date,
                       'taux_tva_pdm': None, 'tva_appelee': 0})
    return sortie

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

def _rendre_trimestriel(app_test, flux, ouverture=0, annee=2026, trimestre=1):
    """Documentation retirée de la version publique."""
    from flask import render_template
    from db.quittances_presentation import avec_presentation_trimestrielle, mois_du_trimestre
    from db.ventilation_loyers import document_de_periode, ventiler_paiements
    ventilation = ventiler_paiements(_flux_dicts(flux), ouverture)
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

def _aucune_ligne(sortie, titre, date_du_flux, cas):
    """Documentation retirée de la version publique."""
    assert titre in sortie, f'{cas} : titre « {titre} » attendu (témoin positif)'
    assert 'Soldé le' not in sortie, f'{cas} : aucune ligne « Soldé le » attendue'
    assert 'Dernier versement le' not in sortie, f'{cas} : aucune ligne « Dernier versement le » attendue'
    assert date_du_flux not in sortie, f'{cas} : la date du flux ({date_du_flux}) ne doit pas être imprimée'

def _cas_a_versement_tardif(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F1', '2026-01', 30000, '2026-01-05'), ('F2', '2026-02', 34631, '2026-02-10')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F1')
    assert '>Quittance de loyer de janvier 2026</td>' in sortie, 'a : quittance de janvier attendue'
    assert 'Soldé le 10/02/2026' in sortie, 'a : « Soldé le 10/02/2026 » attendu (date du versement qui solde)'

def _cas_b_a_l_heure(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_mensuel(app_test, monkeypatch, [('F1', '2026-01', 64631, '2026-01-05')], 'F1')
    assert 'Soldé le 05/01/2026' in sortie, 'b : « Soldé le 05/01/2026 » attendu'
    assert 'Dernier versement le' not in sortie, 'b : une quittance n\'imprime pas « Dernier versement le »'

def _flux_c():
    return [('F3', '2026-03', 20000, '2026-04-05'), ('F4', '2026-04', 14781, '2026-04-20')]

def _cas_c_deux_versements(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_mensuel(app_test, monkeypatch, _flux_c(), 'F3')
    assert '>Reçu de paiement partiel de mars 2026</td>' in sortie, 'c : reçu de paiement partiel de mars attendu'
    assert 'Dernier versement le 20/04/2026' in sortie, 'c : « Dernier versement le 20/04/2026 » attendu'

def _cas_c2_versement_sans_date(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F3', '2026-03', 20000, '2026-04-05'), ('F4', '2026-04', 14781, '')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F3')
    _aucune_ligne(sortie, '>Reçu de paiement partiel de mars 2026</td>', '05/04/2026', 'c2')

def _cas_d_credit_et_deux_versements(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_mensuel(app_test, monkeypatch, _flux_c(), 'F3', ouverture=-10000)
    assert '>Reçu de paiement partiel de mars 2026</td>' in sortie, 'd : reçu de paiement partiel de mars attendu'
    assert 'Dernier versement le 20/04/2026' in sortie, 'd : « Dernier versement le 20/04/2026 » attendu (crédit avec deux versements)'

def _cas_e_credit_versement_autre_flux(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F3', '2026-03', 0, ''), ('F4', '2026-04', 30000, '2026-04-10')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F3', ouverture=-10000)
    assert '>Reçu de paiement partiel de mars 2026</td>' in sortie, 'e : reçu de paiement partiel de mars attendu'
    assert 'Dernier versement le 10/04/2026' in sortie, 'e : « Dernier versement le 10/04/2026 » attendu (versement sur un autre flux)'

def _cas_f2_credit_seul_flux_date(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_mensuel(app_test, monkeypatch, [('F3', '2026-03', 0, '2026-03-31')], 'F3', ouverture=-30000)
    _aucune_ligne(sortie, '>Reçu de paiement partiel de mars 2026</td>', '31/03/2026', 'f2')

def _cas_g_avoir_posterieur_qui_solde(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F3', '2026-03', 34631, '2026-03-05'), ('F4', '2026-04', 10000, '2026-04-10', -30000),
            ('F5', '2026-05', 54631, '2026-05-05')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F3')
    _aucune_ligne(sortie, '>Quittance de loyer de mars 2026</td>', '05/03/2026', 'g')

def _flux_h():
    return [('F1', '2026-01', 20000, '2026-01-05'), ('F2', '2026-02', 14781, '2026-02-20'), ('F3', '2026-03', 0, '')]

def _cas_h2_trimestre_recu(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_trimestriel(app_test, _flux_h())
    assert '>Reçu de paiement partiel du 1T26</td>' in sortie, 'h2 : reçu de paiement partiel du 1T26 attendu'
    assert 'Dernier versement le 20/02/2026' in sortie, 'h2 : « Dernier versement le 20/02/2026 » attendu'

def _cas_h3_trimestre_recu_et_credit(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_trimestriel(app_test, _flux_h(), ouverture=-10000)
    assert '>Reçu de paiement partiel du 1T26</td>' in sortie, 'h3 : reçu de paiement partiel du 1T26 attendu'
    assert 'Dernier versement le 20/02/2026' in sortie, 'h3 : « Dernier versement le 20/02/2026 » attendu (trimestre avec crédit)'

def _cas_i_versement_tout_sur_l_arriere(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    sortie = _rendre_mensuel(app_test, monkeypatch, [('F2', '2026-02', 50000, '2026-02-10')], 'F2', ouverture=100000)
    assert 'Quittance de loyer' not in sortie and 'Reçu' in sortie, 'i : un reçu (pas une quittance) attendu'
    assert 'Dernier versement le' not in sortie, 'i : aucune ligne « Dernier versement le » (rien imputé sur le mois)'
    assert 'Aucun paiement reçu pour : février 2026.' in sortie, 'i : témoin positif « Aucun paiement reçu pour : février 2026. »'

def _cas_j_dates_a_rebours(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F3', '2026-03', 64631, '2026-04-25'), ('F4', '2026-04', 64631, '2026-04-03')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F3')
    assert 'Soldé le 25/04/2026' in sortie, 'j : « Soldé le 25/04/2026 » attendu (ordre de la ventilation, pas ordre des dates)'

def _cas_k_avoir_anterieur(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F2', '2026-02', 0, '', -20000), ('F3', '2026-03', 44631, '2026-03-05')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F3')
    assert 'Soldé le 05/03/2026' in sortie, 'k : « Soldé le 05/03/2026 » attendu (avoir antérieur puis versement)'

def _cas_l_remboursement(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F1', '2026-01', 100000, '2026-01-05'), ('F2', '2026-02', -35369, '2026-02-10'),
            ('F3', '2026-03', 129262, '2026-03-05')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F2')
    assert 'Soldé le 05/03/2026' in sortie, 'l : « Soldé le 05/03/2026 » attendu (remboursement : jamais une date de versement)'

def _cas_m_credit_sert_la_periode_suivante(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    flux = [('F2', '2026-02', 54631, '2026-02-05'), ('F3', '2026-03', 10000, '2026-03-05')]
    sortie = _rendre_mensuel(app_test, monkeypatch, flux, 'F3', ouverture=-10000)
    assert '>Reçu de paiement partiel de mars 2026</td>' in sortie, 'm : reçu de paiement partiel de mars attendu'
    assert 'Dernier versement le 05/03/2026' in sortie, 'm : « Dernier versement le 05/03/2026 » attendu (le crédit sert février)'

def test_cas_a_versement_tardif_temoin(app_test, monkeypatch):
    _cas_a_versement_tardif(app_test, monkeypatch)

def test_cas_b_paye_a_l_heure_temoin(app_test, monkeypatch):
    _cas_b_a_l_heure(app_test, monkeypatch)

def test_cas_c_deux_versements_temoin(app_test, monkeypatch):
    _cas_c_deux_versements(app_test, monkeypatch)

def test_cas_c2_versement_sans_date_aucune_ligne(app_test, monkeypatch):
    _cas_c2_versement_sans_date(app_test, monkeypatch)

def test_cas_d_credit_et_deux_versements(app_test, monkeypatch):
    _cas_d_credit_et_deux_versements(app_test, monkeypatch)

def test_cas_e_credit_et_versement_sur_un_autre_flux(app_test, monkeypatch):
    _cas_e_credit_versement_autre_flux(app_test, monkeypatch)

def test_cas_f2_credit_seul_sur_un_flux_date_aucune_ligne(app_test, monkeypatch):
    _cas_f2_credit_seul_flux_date(app_test, monkeypatch)

def test_cas_g_avoir_posterieur_qui_solde_aucune_ligne(app_test, monkeypatch):
    _cas_g_avoir_posterieur_qui_solde(app_test, monkeypatch)

def test_cas_h2_trimestre_recu_temoin(app_test, monkeypatch):
    _cas_h2_trimestre_recu(app_test, monkeypatch)

def test_cas_h3_trimestre_recu_avec_credit(app_test, monkeypatch):
    _cas_h3_trimestre_recu_et_credit(app_test, monkeypatch)

def test_cas_i_versement_tout_sur_l_arriere_temoin(app_test, monkeypatch):
    _cas_i_versement_tout_sur_l_arriere(app_test, monkeypatch)

def test_cas_j_dates_a_rebours_de_l_ordre_des_flux(app_test, monkeypatch):
    _cas_j_dates_a_rebours(app_test, monkeypatch)

def test_cas_k_avoir_anterieur_puis_versement(app_test, monkeypatch):
    _cas_k_avoir_anterieur(app_test, monkeypatch)

def test_cas_l_remboursement_jamais_une_date(app_test, monkeypatch):
    _cas_l_remboursement(app_test, monkeypatch)

def test_cas_m_credit_qui_sert_la_periode_suivante(app_test, monkeypatch):
    _cas_m_credit_sert_la_periode_suivante(app_test, monkeypatch)

def _document_c_et_ventilation(ouverture=0):
    from db.ventilation_loyers import document_du_mois, ventiler_paiements
    ventilation = ventiler_paiements(_flux_dicts(_flux_c()), ouverture)
    return document_du_mois(ventilation, 'F3'), ventilation

def _controle_ventilation_fabriquee():
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation
    document, ventilation = _document_c_et_ventilation()
    vraie = presentation.date_dernier_versement_periode(document, ventilation, '2026-03')
    premiere = ventilation.mois[0]
    faux_impute = dataclasses.replace(ventilation, mois=(dataclasses.replace(premiere, impute=premiere.impute - 100),
                                                         *ventilation.mois[1:]))
    faux_ouverture = dataclasses.replace(ventilation, mois=(dataclasses.replace(premiere, impute_ouverture=100),
                                                            *ventilation.mois[1:]))
    return (vraie, presentation.date_dernier_versement_periode(document, faux_impute, '2026-03'),
            presentation.date_dernier_versement_periode(document, faux_ouverture, '2026-03'))

def _assert_controle_de_coherence():
    vraie, avec_impute_faux, avec_arriere_faux = _controle_ventilation_fabriquee()
    assert vraie == '20/04/2026', f'témoin : la vraie ventilation doit donner 20/04/2026, rendu {vraie!r}'
    assert avec_impute_faux == '', f"un `impute` qui diverge de la file doit faire DISPARAÎTRE la date (aucune ligne), rendu {avec_impute_faux!r}"
    assert avec_arriere_faux == '', f"des parts de l'arriéré qui divergent doivent faire DISPARAÎTRE la date, rendu {avec_arriere_faux!r}"

def test_controle_de_coherence_ventilation_fabriquee_aucune_date(app_test):
    _assert_controle_de_coherence()

def _tombe(cas, attendu, app_test, monkeypatch, etiquette):
    """Documentation retirée de la version publique."""
    with pytest.raises(AssertionError) as erreur:
        cas(app_test, monkeypatch)
    print(f'MUTANT {etiquette} :', str(erreur.value).splitlines()[0])
    assert attendu in str(erreur.value)

def _ancien_dernier_versement(presentation):
    """Documentation retirée de la version publique."""
    def date_fonds_atteints(ventilation, seuil):
        if seuil <= 0:
            return ''
        datees = sorted((m.date_encaissement, m.encaisse_rattache) for m in ventilation.mois
                        if m.date_encaissement and m.encaisse_rattache > 0)
        cumul = 0
        for date_encaissement, montant in datees:
            cumul += montant
            if cumul >= seuil:
                return presentation.date_jj_mm_aaaa(date_encaissement)
        return ''

    def ancien(document, ventilation=None, dernier_mois=None):
        if document.get('code') not in ('recu_partiel', 'recu_versement') or document.get('paye', 0) <= 0:
            return ''
        if ventilation is not None and dernier_mois:
            consomme = (sum(m.impute_ouverture for m in ventilation.mois)
                        + sum(m.impute for m in ventilation.mois if m.mois <= dernier_mois))
            date = date_fonds_atteints(ventilation, consomme)
            if date:
                return date
        lignes = document.get('lignes')
        if lignes is None:
            lignes = [document['ligne']] if document.get('ligne') is not None else []
        dates = [m.date_encaissement for m in lignes if m.impute > 0 and m.date_encaissement]
        return presentation.date_jj_mm_aaaa(max(dates)) if dates else ''
    return ancien

@pytest.mark.parametrize('cas, attendu', [
    (_cas_d_credit_et_deux_versements, 'Dernier versement le 20/04/2026'),
    (_cas_e_credit_versement_autre_flux, 'Dernier versement le 10/04/2026'),
    (_cas_h3_trimestre_recu_et_credit, 'Dernier versement le 20/02/2026'),
], ids=['d', 'e', 'h3'])
def test_verrou_mutant_seuil_avec_credit(app_test, monkeypatch, cas, attendu):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation
    monkeypatch.setattr(presentation, 'date_dernier_versement_periode', _ancien_dernier_versement(presentation))
    _tombe(cas, attendu, app_test, monkeypatch, 'seuil avec crédit')

def test_verrou_mutant_avoir_posterieur_ignore(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation
    reel = presentation._fonds_du_flux
    monkeypatch.setattr(presentation, '_fonds_du_flux',
                        lambda m: [lot for lot in reel(m) if not (lot[0] == 'avoir' and m.mois > '2026-03')])
    monkeypatch.setattr(presentation, '_parts_coherentes', lambda ventilation, parts: True)
    _tombe(_cas_g_avoir_posterieur_qui_solde, "aucune ligne « Soldé le » attendue", app_test, monkeypatch, 'avoir postérieur ignoré')

def test_verrou_mutant_credit_oublie_dans_la_file(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation
    monkeypatch.setattr(presentation, '_credit_d_ouverture', lambda ventilation: [])
    _tombe(_cas_m_credit_sert_la_periode_suivante, 'Dernier versement le 05/03/2026', app_test, monkeypatch, 'crédit oublié')

def test_verrou_mutant_ordre_des_dates(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation

    def par_ordre_des_dates(document, ventilation):
        lignes = document.get('lignes')
        if lignes is None:
            lignes = [document['ligne']]
        ids = {m.id_transaction for m in lignes}
        lots = sorted([m.date_encaissement, m.encaisse_rattache, m.mois] for m in ventilation.mois if m.encaisse_rattache > 0)
        parts = []
        for m in ventilation.mois:
            du = max(0, m.appele_propre)
            while du and lots:
                pris = min(du, lots[0][1])
                if m.id_transaction in ids:
                    parts.append(('versement', lots[0][0], pris, lots[0][2]))
                du -= pris
                lots[0][1] -= pris
                if not lots[0][1]:
                    lots.pop(0)
        return parts
    monkeypatch.setattr(presentation, '_parts_imputees', par_ordre_des_dates)
    _tombe(_cas_j_dates_a_rebours, 'Soldé le 25/04/2026', app_test, monkeypatch, 'ordre des dates')

def test_verrou_mutant_date_du_versement_propre(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation
    monkeypatch.setattr(presentation, 'date_solde_periode',
                        lambda document, ventilation=None, dernier_mois=None: presentation.date_jj_mm_aaaa(
                            document['ligne'].date_encaissement) if document.get('code') == 'quittance' else '')
    _tombe(_cas_a_versement_tardif, 'Soldé le 10/02/2026', app_test, monkeypatch, 'versement propre')

@pytest.mark.parametrize('cas', [_cas_c_deux_versements, _cas_h2_trimestre_recu, _cas_d_credit_et_deux_versements,
                                 _cas_h3_trimestre_recu_et_credit], ids=['c', 'h2', 'd', 'h3'])
def test_verrou_mutant_premier_versement_au_lieu_du_dernier(app_test, monkeypatch, cas):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation

    def premier(document, ventilation=None, dernier_mois=None):
        if document.get('code') not in ('recu_partiel', 'recu_versement') or ventilation is None:
            return ''
        return presentation.date_jj_mm_aaaa(min(m.date_encaissement for m in ventilation.mois
                                                if m.date_encaissement and m.encaisse_rattache > 0))
    monkeypatch.setattr(presentation, 'date_dernier_versement_periode', premier)
    _tombe(cas, 'Dernier versement le', app_test, monkeypatch, 'premier au lieu du dernier')

def test_verrou_mutant_parts_de_l_arriere_comptees(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation

    def avec_arriere(document, ventilation=None, dernier_mois=None):
        if document.get('code') not in ('recu_partiel', 'recu_versement') or ventilation is None:
            return ''
        parts = presentation._file_de_parts(ventilation)
        lignes = document.get('lignes')
        if lignes is None:
            lignes = [document['ligne']]
        choisies = list(parts.get(('O',), []))
        for m in lignes:
            choisies += parts.get(('L', m.id_transaction), [])
        return presentation._plus_recent_versement([p[1:] for p in sorted(choisies)])
    monkeypatch.setattr(presentation, 'date_dernier_versement_periode', avec_arriere)
    _tombe(_cas_i_versement_tout_sur_l_arriere, 'aucune ligne « Dernier versement le »', app_test, monkeypatch,
           "parts de l'arriéré comptées")

def test_verrou_mutant_part_versee_sans_date_ignoree(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation

    def ancien(parts):
        dates = [date for origine, date, _, _ in parts if origine == presentation.ORIGINE_VERSEMENT and date]
        return presentation.date_jj_mm_aaaa(max(dates)) if dates else ''
    monkeypatch.setattr(presentation, '_plus_recent_versement', ancien)
    _tombe(_cas_c2_versement_sans_date, 'aucune ligne « Dernier versement le » attendue', app_test, monkeypatch,
           'part versée sans date ignorée')

def test_mutant_equivalent_garde_paye_retiree_cas_i_reste_vert(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation

    def sans_garde(document, ventilation=None, dernier_mois=None):
        if document.get('code') not in ('recu_partiel', 'recu_versement'):
            return ''
        return presentation._plus_recent_versement(presentation._parts_imputees(document, ventilation) or [])
    monkeypatch.setattr(presentation, 'date_dernier_versement_periode', sans_garde)
    _cas_i_versement_tout_sur_l_arriere(app_test, monkeypatch)

def test_verrou_mutant_sans_controle_de_coherence(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation
    monkeypatch.setattr(presentation, '_parts_coherentes', lambda ventilation, parts: True)
    with pytest.raises(AssertionError) as erreur:
        _assert_controle_de_coherence()
    print('MUTANT sans contrôle de cohérence :', str(erreur.value).splitlines()[0])
    assert 'DISPARAÎTRE' in str(erreur.value)
