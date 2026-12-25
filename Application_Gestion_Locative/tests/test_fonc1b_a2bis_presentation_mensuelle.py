"""Documentation retirée de la version publique."""
import html
import re

import pytest

MOIS_ET_TITRES = [
    ('01', 'Quittance de loyer de janvier 2026'), ('02', 'Quittance de loyer de février 2026'),
    ('03', 'Quittance de loyer de mars 2026'), ('04', "Quittance de loyer d'avril 2026"),
    ('05', 'Quittance de loyer de mai 2026'), ('06', 'Quittance de loyer de juin 2026'),
    ('07', 'Quittance de loyer de juillet 2026'), ('08', "Quittance de loyer d'août 2026"),
    ('09', 'Quittance de loyer de septembre 2026'), ('10', "Quittance de loyer d'octobre 2026"),
    ('11', 'Quittance de loyer de novembre 2026'), ('12', 'Quittance de loyer de décembre 2026'),
]

def _bilan(anterieur, periode, total, regle, net):
    """Documentation retirée de la version publique."""
    return {'solde_anterieur': anterieur, 'periode': periode, 'total': total, 'regle': regle, 'net': net}

def _document(**surcharges):
    """Documentation retirée de la version publique."""
    document = {
        'code': 'quittance', 'libelle': 'Quittance', 'titre': 'QUITTANCE DE LOYER',
        'appele': 56200, 'paye': 56200, 'recu': 56200, 'reste_loyer': 0, 'versement_ouverture': 0,
        'mention_imputation': '', 'remises': [], 'remboursements': [], 'solde_compte': 0, 'statut': 'Soldé',
        'libelle_provisions': 'Provision pour charges', 'identifiant_fiscal_local': '',
        'bilan': _bilan(0, 56200, 56200, 56200, 0), 'reprise_depuis': '',

        'solde_anterieur': 0, 'regularisations': [],
    }
    document.update(surcharges)
    return document

def _flux(document=None, **surcharges):
    t = {
        'id_transaction': 'Q-2026-03-12', 'id_locataire': 12, 'mois_facturation': '2026-03',
        'numero_quittance': 'Q-2026-03-12', 'date_encaissement': '2026-03-09',
        'loyer_hc_appele': 52800, 'charges_appelees': 3400,
        'nom_societe': 'SCI Exemple', 'forme_juridique': 'Société civile immobilière', 'capital_social': 100000,
        'adresse_siege': "1 rue de l'Exemple, 99999 Ville-Exemple", 'rcs': '', 'greffe': 'Exempleville',
        'representant_legal': 'M. A.B.', 'siret': '99999999999999',
        'identite_complete': 'Mme C.D.', 'email_contact': 'locataire@example.invalid',
        'adresse_complete': '2 rue du Modèle, 99999 Ville-Exemple', 'type_lot': 'Appartement',
        'regime_location': 'Nu', 'surface_m2': 42, 'dpe_classe': 'D', 'zone_tendue': 1,
        'irl_date_revision': '2026-01-01', 'irl_valeur': 102.11, 'irl_trimestre': 'T3 2025',
        'document_paiement': document or _document(),
    }
    t.update(surcharges)
    return t

def _rendre(app_test, t, today='10/03/2026'):
    from flask import render_template
    app = app_test.application if hasattr(app_test, 'application') else app_test
    with app.test_request_context():
        sortie = render_template('quittance_pdf.html', t=t, today=today, qr_base64=None, code_verification='')
    return html.unescape(sortie)

def _texte(sortie):
    """Documentation retirée de la version publique."""
    return re.sub(r'\s+', ' ', sortie)

@pytest.mark.parametrize('mois, titre', MOIS_ET_TITRES)
def test_titre_des_douze_mois_avec_l_annee_et_les_elisions(app_test, mois, titre):
    sortie = _rendre(app_test, _flux(mois_facturation=f'2026-{mois}', numero_quittance=f'Q-2026-{mois}-12'))
    assert f'>{titre}</td>' in sortie

@pytest.mark.parametrize('code', ['recu_partiel', 'recu_versement'])
def test_titre_du_recu_mensuel_unique_avec_elision(app_test, code):
    document = _document(code=code, paye=20000, recu=20000, reste_loyer=36200)
    sortie = _rendre(app_test, _flux(document, mois_facturation='2026-04', numero_quittance='Q-2026-04-12'))
    assert ">Reçu de paiement partiel d'avril 2026</td>" in sortie
    assert 'Reçu de versement' not in sortie
    assert 'Quittance de loyer' not in sortie

def test_numero_au_dessus_de_la_bande_et_une_seule_fois(app_test):
    sortie = _rendre(app_test, _flux())
    assert sortie.count('Q-2026-03-L12') == 1
    assert 'N° Q-2026-03-L12' in sortie
    assert sortie.index('N° Q-2026-03-L12') < sortie.index('Quittance de loyer de mars 2026')
    assert 'ANN-' not in sortie

def test_numero_stocke_vide_n_imprime_aucun_numero(app_test):
    sortie = _rendre(app_test, _flux(numero_quittance=''))
    assert 'N° ' not in sortie
    assert 'Q-2026-03' not in sortie

def _ventilation(*flux):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import ventiler_paiements
    return ventiler_paiements([{'id_transaction': i, 'mois_facturation': m, 'loyer_hc_appele': hc,
                                'charges_appelees': ch, 'total_encaisse_reel': enc,
                                'taux_tva_pdm': None, 'tva_appelee': 0}
                               for i, m, hc, ch, enc in flux], 0)

def _document_presente(ventilation, id_transaction, monkeypatch, regularisations=()):
    """Documentation retirée de la version publique."""
    from db import quittances_presentation as presentation
    from db.ventilation_loyers import document_du_mois
    monkeypatch.setattr(presentation, 'regularisations_a_imprimer', lambda *a, **k: list(regularisations))
    document = document_du_mois(ventilation, id_transaction)
    document = {**document, 'libelle_provisions': '', 'identifiant_fiscal_local': ''}
    return presentation.avec_presentation_mensuelle(document, 12, ventilation)

def test_regularisation_datee_dans_le_mois_n_est_ni_dans_le_detail_ni_dans_les_totaux(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    ventilation = _ventilation(('Q-2026-03-12', '2026-03', 52800, 3400, 56200))
    sans = _document_presente(ventilation, 'Q-2026-03-12', monkeypatch)
    avec = _document_presente(ventilation, 'Q-2026-03-12', monkeypatch, [{'annee': 2025, 'ecart': -1475}])
    sortie = _texte(_rendre(app_test, _flux(avec)))
    assert 'Régularisation' not in sortie
    assert '1475' not in sortie and '14,75' not in sortie
    assert ('<td>0,00 €</td><td>562,00 €</td><td>562,00 €</td><td>562,00 €</td><td class="net-a-payer">0,00 €</td>') in sortie
    assert avec['bilan'] == sans['bilan'] == _bilan(0, 56200, 56200, 56200, 0)

@pytest.mark.parametrize('nom, flux, id_flux, attendu', [
    ('mois soldé', [('A', '2026-03', 52800, 3400, 56200)], 'A', _bilan(0, 56200, 56200, 56200, 0)),
    ('mois partiel avec solde antérieur',
     [('F', '2026-02', 52800, 3400, 42500), ('A', '2026-03', 52800, 3400, 9100)], 'A', _bilan(13700, 56200, 69900, 9100, 60800)),
    ('trop-perçu', [('A', '2026-03', 52800, 3400, 60000)], 'A', _bilan(0, 56200, 56200, 60000, -3800)),
    ('avoir', [('A', '2026-03', -5000, 0, 0)], 'A', _bilan(0, -5000, -5000, 0, -5000)),
])
def test_cases_du_bilan_egales_a_la_ventilation(nom, flux, id_flux, attendu):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import cases_bilan
    from db.ventilation_loyers import document_du_mois
    ventilation = _ventilation(*flux)
    cases = cases_bilan(ventilation, '2026-03', '2026-03')
    assert cases == attendu
    ligne = document_du_mois(ventilation, id_flux)['ligne']
    assert cases['periode'] == ligne.appele_propre
    assert cases['regle'] == ligne.encaisse_rattache
    assert cases['net'] == ligne.solde_apres
    assert cases['total'] - cases['regle'] == cases['net']

def test_bilan_rendu_de_la_ventilation_du_document_4_de_la_maquette(app_test, monkeypatch):
    ventilation = _ventilation(('F', '2026-02', 52800, 3400, 42500), ('A', '2026-03', 52800, 3400, 9100))
    document = _document_presente(ventilation, 'A', monkeypatch)
    sortie = _texte(_rendre(app_test, _flux(document)))
    assert ('<td>137,00 €</td><td>562,00 €</td><td>699,00 €</td><td>91,00 €</td><td class="net-a-payer">608,00 €</td>') in sortie

def test_detail_et_bilan_a_cinq_colonnes_avec_solde_anterieur(app_test):
    document = _document(code='recu_partiel', bilan=_bilan(13700, 56200, 69900, 9100, 60800), appele=56200, paye=0,
                         recu=9100, versement_ouverture=9100, reste_loyer=56200)
    sortie = _texte(_rendre(app_test, _flux(document)))
    assert 'Indice de référence des loyers : 102,11' in sortie
    assert 'Mois de mars</td><td class="montant">528,00 €' in sortie
    assert ('<th>Solde antérieur</th><th>Mois</th><th>Total</th><th>Réglé</th><th>Net à payer</th></tr>'
            ' <tr><td>137,00 €</td><td>562,00 €</td><td>699,00 €</td><td>91,00 €</td>'
            '<td class="net-a-payer">608,00 €</td>') in sortie

def test_solde_anterieur_absent_dit_non_disponible_et_retire_net_a_payer(app_test):
    document = _document(bilan=_bilan(None, 56200, 56200, 56200, None), reprise_depuis='mars 2026')
    sortie = _texte(_rendre(app_test, _flux(document)))
    assert 'non disponible (suivi depuis mars 2026)' in sortie
    assert 'Net à payer' not in sortie
    assert '<td>562,00 €</td><td>562,00 €</td><td>562,00 €</td>' in sortie

def test_solde_anterieur_connu_garde_net_a_payer(app_test):
    sortie = _texte(_rendre(app_test, _flux()))
    assert 'Net à payer' in sortie
    assert 'non disponible' not in sortie

def test_solde_le_sous_le_bilan(app_test):
    sortie = _rendre(app_test, _flux(_document(solde_le='09/03/2026')))
    assert 'Soldé le 09/03/2026' in sortie
    assert sortie.index('Soldé le') > sortie.index('Net à payer')

def test_versement_entierement_sur_l_arriere_deux_lignes_et_aucune_date(app_test):
    document = _document(code='recu_versement', paye=0, recu=9100, versement_ouverture=9100, reste_loyer=56200,
                         bilan=_bilan(13700, 56200, 69900, 9100, 60800))
    sortie = _texte(_rendre(app_test, _flux(document)))
    assert "Versement reçu, imputé sur l'arriéré antérieur : 91,00 €" in sortie
    assert 'Versement reçu le' not in sortie
    assert 'Aucun paiement reçu pour : mars 2026.' in sortie
    assert 'Soldé le' not in sortie
    assert 'Dernier versement le' not in sortie

def test_versement_sur_l_arriere_imprime_avant_le_bilan_et_remplace_l_ancien_texte(app_test):
    """Documentation retirée de la version publique."""
    document = _document(code='recu_versement', paye=0, recu=9100, versement_ouverture=9100, reste_loyer=56200,
                         bilan=_bilan(13700, 56200, 69900, 9100, 60800))
    for flux in (_flux(document), _flux(document, date_encaissement='')):
        sortie = _texte(_rendre(app_test, flux))
        assert "Versement reçu, imputé sur l'arriéré antérieur : 91,00 €" in sortie
        assert 'Versement reçu le' not in sortie
        assert "Versement imputé sur l'arriéré antérieur" not in sortie
        assert sortie.index('Versement reçu') < sortie.index('<th>Solde antérieur</th>')

def test_designation_du_lot_au_dessus_de_l_adresse_sous_bien_loue(app_test):
    avec = _rendre(app_test, _flux(type_lot='Appartement', numero_lot='2'))
    designation = avec.index('Appartement n° 2')
    assert avec.index('Bien loué') < designation
    assert avec.index('<div>2 rue du Modèle, 99999 Ville-Exemple</div>', designation) > designation
    assert '<div class="val">Appartement n° 2</div>' in avec
    sans = _rendre(app_test, _flux(type_lot='Appartement', numero_lot=''))
    assert 'Appartement n°' not in sans

ADRESSE_DU_BIEN = '<div>2 rue du Modèle, 99999 Ville-Exemple</div>'

def test_designation_type_et_numero_si_les_deux_sont_remplis(app_test):
    """Documentation retirée de la version publique."""
    sortie = _rendre(app_test, _flux(type_lot='Local commercial', numero_lot='4'))
    assert '<div class="val">Local commercial n° 4</div>' in sortie
    assert ADRESSE_DU_BIEN in sortie

def test_designation_type_seul_si_le_numero_est_vide(app_test):
    """Documentation retirée de la version publique."""
    sortie = _rendre(app_test, _flux(type_lot='Appartement', numero_lot=''))
    assert '<div class="val">Appartement</div>' in sortie
    designation = sortie.index('<div class="val">Appartement</div>')
    assert sortie.index('Bien loué') < designation < sortie.index(ADRESSE_DU_BIEN, designation)
    assert 'Appartement n°' not in sortie
    assert 'n° </div>' not in sortie

def test_designation_absente_si_le_type_est_vide_adresse_seule(app_test):
    """Documentation retirée de la version publique."""
    sortie = _rendre(app_test, _flux(type_lot='', numero_lot='7'))
    assert '<div class="val">2 rue du Modèle, 99999 Ville-Exemple</div>' in sortie
    assert 'n° 7' not in sortie

def test_paiement_partiel_du_mois_garde_dernier_versement_le_sans_aucun_paiement_recu(app_test):
    document = _document(code='recu_partiel', paye=20000, recu=20000, reste_loyer=36200, dernier_versement_le='09/03/2026')
    sortie = _texte(_rendre(app_test, _flux(document)))
    assert 'Dernier versement le 09/03/2026' in sortie
    assert 'Aucun paiement reçu' not in sortie
    assert 'Ce document est un reçu de paiement partiel : il ne vaut pas quittance' in sortie

def test_mentions_de_la_societe_en_ligne_separees_par_un_demi_cadratin(app_test):
    sortie = _texte(_rendre(app_test, _flux()))
    assert ("<p class=\"mentions-legales\">SCI Exemple – Société civile immobilière – Capital social : "
            "1 000,00 € – Siège social : 1 rue de l'Exemple, 99999 Ville-Exemple – RCS Exempleville</p>") in sortie
    assert sortie.index('mentions-legales') < sortie.index('Quittance délivrée gratuitement (article 21')

@pytest.mark.parametrize('forme', ['', 'Nom propre', 'Personne physique'])
def test_bailleur_en_nom_propre_aucune_mention_de_societe(app_test, forme):
    """Documentation retirée de la version publique."""
    t = _flux(nom_societe='M. E.F.', forme_juridique=forme, capital_social=0, rcs='', greffe='', representant_legal='',
              adresse_siege="3 rue de l'Essai, 99999 Ville-Exemple")
    sortie = _rendre(app_test, t)
    assert 'mentions-legales' not in sortie.split('</style>')[1]
    for texte in ('Capital social', 'Siège social', 'RCS', 'Société civile', 'représentée par'):
        assert texte not in sortie
    assert 'Le bailleur : M. E.F.' in sortie
    assert "3 rue de l'Essai, 99999 Ville-Exemple" in sortie

def test_libelle_des_provisions_de_la_fiche_imprime_a_la_place_du_libelle_habituel(app_test):
    personnalise = _rendre(app_test, _flux(_document(libelle_provisions='Provisions pour charges, eau froide')))
    assert 'Provisions pour charges, eau froide</td>' in personnalise
    assert 'Provision pour charges</td>' not in personnalise
    habituel = _rendre(app_test, _flux(_document(libelle_provisions='')))
    assert 'Provision pour charges</td>' in habituel

def test_identifiant_fiscal_sous_bien_loue_mot_pour_mot_et_ligne_absente_si_vide(app_test):
    avec = _rendre(app_test, _flux(_document(identifiant_fiscal_local='ID-FICTIF-0001')))
    assert 'Identifiant fiscal du local : ID-FICTIF-0001' in avec
    assert avec.index('Bien loué') < avec.index('Identifiant fiscal du local') < avec.index('Période')
    sans = _rendre(app_test, _flux(_document(identifiant_fiscal_local='')))
    assert 'Identifiant fiscal' not in sans

def test_periode_fait_le_et_bailleur(app_test):
    sortie = _rendre(app_test, _flux())
    assert 'Du 1er au 31 mars 2026' in sortie
    assert 'Fait le 10/03/2026' in sortie
    assert 'Le bailleur : SCI Exemple' in sortie
    assert 'Le bailleur (ou son représentant) certifie avoir reçu la somme mentionnée ci-dessus.' in sortie

@pytest.mark.parametrize('retire', ['Émise le', 'Émis le', 'SIRET', 'Email', 'Type', 'Régime', 'Statut',
                                    'Surface habitable', 'Classe DPE', 'Zone tendue', 'IRL appliqué',
                                    'Document généré automatiquement', 'Total appelé', 'Somme reçue',
                                    'Solde de votre compte'])
def test_texte_retire_absent(app_test, retire):

    sortie = _rendre(app_test, _flux(_document(solde_compte=5000), type_lot='Local commercial'))
    assert retire not in sortie
