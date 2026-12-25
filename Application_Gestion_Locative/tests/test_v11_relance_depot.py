"""Documentation retirée de la version publique."""
import html
import re
import sqlite3

import pytest

from helpers import montant_fr

LOC, DEPART = 'loc_parti', '2026-03-31'

def _ecrire(db, requete, valeurs=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, valeurs)
        conn.commit()
    finally:
        conn.close()

def _inserer(db, table, champs):
    _ecrire(db, f"INSERT INTO {table} ({', '.join(champs)}) VALUES ({', '.join('?' * len(champs))})", tuple(champs.values()))

def _semer(db, dus, encaisse=0, depot=56000, restitution=None, regul=None, parti=True, virement=None):
    """Documentation retirée de la version publique."""
    _ecrire(db, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_parti', 'SCI Fictive', 0)")
    _ecrire(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, regime_location, archive) "
                "VALUES ('bien_parti', 'soc_parti', '1 rue Fictive', 40, 'Vide', 0)")
    _inserer(db, 'locataires', {
        'id_locataire': LOC, 'identite_complete': 'Preneur Fictif', 'id_bien_affecte': 'bien_parti',
        'date_entree_bail': '2025-01-01', 'statut_locataire': 'Sorti' if parti else 'Actif', 'loyer_hc_bail': 70000,
        'charges_bail': 6000, 'depot_garantie': depot, 'solde_ouverture': 0, 'email_contact': 'preneur@example.test'})
    _inserer(db, 'flux_financiers', {
        'id_transaction': 'F-02', 'id_locataire': LOC, 'mois_facturation': '2026-02', 'loyer_hc_appele': dus - 6000,
        'charges_appelees': 6000, 'total_appele': dus, 'total_encaisse_reel': encaisse})
    if parti:
        _inserer(db, 'historique_occupation', {'id_bien': 'bien_parti', 'id_locataire': LOC, 'date_debut': '2025-01-01',
                                               'date_fin': DEPART})
    if restitution is not None:
        _inserer(db, 'restitutions_dg', {'id_restitution': 'r1', 'id_locataire': LOC, 'montant_dg': depot,
                                         'depot_initial': depot, **restitution})
    if regul is not None:
        ecart, statut, envoi = regul
        _inserer(db, 'regularisations_charges', {
            'id_reg': f'REG-2026-{LOC}', 'id_locataire': LOC, 'annee': 2026, 'charges_appelees': 12000,
            'charges_reelles': 12000 + ecart, 'ecart': ecart, 'charges_appelees_modifiee_manuellement': 1, 'statut': statut,
            'date_envoi_decompte': envoi})
    if virement is not None:
        montant, statut_lien = virement
        _inserer(db, 'releve_bancaire', {'id_ligne': 'L1', 'date_operation': '2026-05-02', 'montant': montant})
        _inserer(db, 'rapprochements', {
            'id_origine': f'REG-2026-{LOC}', 'type_origine': 'regularisation', 'type_flux': 'releve_bancaire', 'id_flux': 'L1',
            'montant_centimes': abs(montant), 'statut': statut_lien})

RETENU_560 = {'retenue_loyers': 56000, 'deductions': 56000, 'montant_restitue': 0, 'statut': 'En cours'}
PARTIELLE = {'retenue_loyers': 30000, 'deductions': 30000, 'montant_restitue': 70000, 'statut': 'En cours'}

def _retenu(depot):
    return f"Retenu sur votre dépôt de garantie de {montant_fr(depot)}"

def _conserve(depot):
    return f"Dépôt de garantie de {montant_fr(depot)}, conservé et déduit"

RENDU_TOUT = {'montant_restitue': 56000, 'statut': 'Restitué'}
ENVOYE = '2026-04-10'
REGLEE_SEULE = dict(dus=74520, encaisse=74520, restitution=RENDU_TOUT, regul=(15000, 'Régularisé', ENVOYE))
REGUL = "Régularisation des charges de l'année 2026"
REGUL_SEULE = ('reglee_rien_d_autre_du', 'versement_partiel', 'virement_rapproche')
TROP = "Versé en trop sur vos loyers"

CAS = {
    'cas_joue': (dict(dus=74520, restitution=RETENU_560), 18520, 74520, 56000, [(_retenu(56000), -56000)], True),
    'aucune_restitution': (dict(dus=74520), 18520, 74520, 56000, [(_conserve(56000), -56000)], True),
    'partielle_en_cours': (dict(dus=150000, depot=100000, restitution=PARTIELLE), 50000, 150000, 100000,
                           [(_retenu(100000), -100000)], True),
    'restitue': (dict(dus=150000, depot=100000, restitution={**PARTIELLE, 'statut': 'Restitué'}), 120000, 150000, 30000,
                 [(_retenu(100000), -30000)], True),
    'degradations_d_abord': (dict(dus=100000, depot=80000, restitution={
        'retenue_degradations': 30000, 'retenue_loyers': 50000, 'deductions': 80000, 'montant_restitue': 0,
        'statut': 'En cours'}), 50000, 100000, 50000, [(_retenu(80000), -50000)], True),
    'paiement_apres_la_sortie': (dict(dus=74520, encaisse=10000, restitution=RETENU_560), 8520, 64520, 56000,
                                 [(_retenu(56000), -56000)], True),
    'paiement_qui_solde_tout': (dict(dus=74520, encaisse=18520, restitution=RETENU_560), 0, 56000, 56000,
                                [(_retenu(56000), -56000)], True),
    'regularisation_due': (dict(dus=74520, regul=(6000, 'A régulariser', ENVOYE)), 24520, 80520, 56000,
                           [(REGUL, 6000), (_conserve(56000), -56000)], True),

    'decompte_pas_envoye': (dict(dus=74520, regul=(6000, 'A régulariser', '')), 18520, 74520, 56000,
                            [(_conserve(56000), -56000)], False),
    'arretee_pas_envoyee': (dict(dus=74520, regul=(6000, 'Régularisé', '')), 18520, 74520, 56000,
                            [(_conserve(56000), -56000)], False),
    'pas_envoyee_rien_d_autre_du': ({**REGLEE_SEULE, 'regul': (15000, 'Régularisé', '')}, 0, 0, 0, [], False),
    'regularisation_en_sa_faveur': (dict(dus=74520, regul=(-6000, 'A régulariser', '')), 12520, 68520, 56000,
                                    [(REGUL, -6000), (_conserve(56000), -56000)], True),
    'regularisation_deja_reglee': (dict(dus=74520, regul=(6000, 'Régularisé', ENVOYE)), 24520, 80520, 56000,
                                   [(REGUL, 6000), (_conserve(56000), -56000)], True),
    'reglee_rien_d_autre_du': (REGLEE_SEULE, 15000, 15000, 0, [(REGUL, 15000)], True),
    'versement_qui_solde': ({**REGLEE_SEULE, 'encaisse': 89520}, 0, 0, 0, [], True),
    'versement_partiel': ({**REGLEE_SEULE, 'encaisse': 84520}, 5000, 5000, 0, [(TROP, -10000), (REGUL, 15000)], True),
    'virement_rapproche': ({**REGLEE_SEULE, 'virement': (15000, 'rapproche')}, 15000, 15000, 0, [(REGUL, 15000)], True),
    'locataire_en_place': (dict(dus=74520, parti=False), 74520, 74520, 0, [], False),
}

@pytest.fixture
def envois(monkeypatch):
    """Documentation retirée de la version publique."""
    from routes.locatif import relances

    messages = []

    class FausseMessagerie:
        def __init__(self, *_a, **_k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def ehlo(self):
            pass

        def starttls(self):
            pass

        def login(self, *_a):
            pass

        def sendmail(self, _de, _a, message):
            messages.append(message)

    monkeypatch.setattr(relances.smtplib, 'SMTP', FausseMessagerie)
    monkeypatch.setattr(relances, 'get_parametres_smtp', lambda: {
        'smtp_host': 'smtp.example.test', 'smtp_user': 'bailleur@example.test', 'smtp_password': 'fictif',
        'smtp_from': 'bailleur@example.test', 'smtp_port': 587})
    return messages

@pytest.fixture
def pdfs(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    from flask import render_template
    from routes.locatif import relances

    pages = []

    def rendre(gabarit, contexte, _nom):
        pages.append(render_template(gabarit, **contexte))
        return 'pdf'

    monkeypatch.setattr(relances, 'generer_pdf_depuis_template', rendre)
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fictif')
    monkeypatch.setattr(pdf_service, 'generer_qr_authenticite', lambda *_a, **_k: None)
    monkeypatch.setattr(pdf_service, 'calculer_code_verification', lambda *_a, **_k: 'code')
    return pages

def _corps(message):
    import email
    partie = email.message_from_string(message).get_payload()[0]
    return partie.get_payload(decode=True).decode('utf-8')

def _sommes():
    from db.gestion import get_montant_du_et_detail
    return get_montant_du_et_detail(LOC)['sommes']

@pytest.mark.parametrize('cas', list(CAS))
def test_les_canaux_disent_le_meme_total(app_test, db_test, envois, pdfs, monkeypatch, cas):
    from db.loyers import get_impayes
    from db.operations import calculer_solde_tout_compte
    from routes.locatif import relances

    monkeypatch.setattr(relances, 'rendre_template_email', lambda *_a, **_k: None)

    semis, total, avant, deduit, ajustements, comme_le_solde = CAS[cas]
    _semer(db_test, **semis)

    with app_test.application.app_context():
        sommes = _sommes()
        assert (sommes['total_du'], sommes['total_avant_depot'], sommes['depot_deduit']) == (total, avant, deduit)
        assert sommes['depot_a_verifier'] == ''
        assert [ligne['montant_du'] for ligne in get_impayes()] == ([total] if total else [])
        if comme_le_solde:
            assert -calculer_solde_tout_compte(LOC, DEPART)['synthese']['solde_final'] == total
    if not total:
        assert (sommes['nb_mois'], sommes['plus_ancien'], tuple(sommes['mois_loyer'])) == (0, None, ())

    apercu = app_test.get(f'/relances/{LOC}').get_data(as_text=True)
    pdf = app_test.get(f'/relances/{LOC}/pdf')
    courriel = app_test.post(f'/relances/{LOC}/email')
    assert courriel.status_code == 302

    if not total:
        assert 'data-testid="lettre-papier"' not in apercu
        assert pdf.status_code == 302 and not pdfs and not envois
        return

    assert int(re.search(r'data-testid="total-du" data-centimes="(-?\d+)"', apercu).group(1)) == total
    assert sum(int(v) for v in re.findall(r'data-testid="reste-periode" data-centimes="(-?\d+)"', apercu)) == total
    page_pdf, corps = html.unescape(pdfs[0]), _corps(envois[0])
    texte = html.unescape(apercu)
    assert montant_fr(total) in page_pdf.split('Total dû', 1)[1]

    ecrit = montant_fr if cas in REGUL_SEULE else lambda centimes: f"{centimes / 100:.2f} €"
    assert ecrit(total) in corps
    for libelle, montant in ajustements:
        assert libelle in texte and montant_fr(montant) in texte
        assert libelle in page_pdf and montant_fr(montant) in page_pdf
        assert f"{libelle} : {ecrit(montant)}" in corps
    if not ajustements:
        assert 'dépôt de garantie' not in texte.split('data-testid="lettre-tableau"', 1)[1].split('</table>', 1)[0]

@pytest.mark.parametrize('cas, avertit', [('aucune_restitution', True), ('cas_joue', False)])
def test_l_apercu_dit_qu_aucune_restitution_n_est_enregistree(app_test, db_test, cas, avertit):
    _semer(db_test, **CAS[cas][0])

    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))

    assert _retenu(56000) in apercu or _conserve(56000) in apercu
    assert ("Aucune restitution du dépôt n'est enregistrée" in apercu) is avertit
    lettre = apercu.split('data-testid="lettre-papier"', 1)[1]
    assert "Aucune restitution du dépôt" not in lettre

def test_deduction_non_detaillee_aucune_lettre_ne_sort(app_test, db_test, envois, pdfs):
    from db.loyers import get_impayes

    _semer(db_test, 74520, restitution={'deductions': 40000, 'montant_restitue': 16000, 'statut': 'En cours'})
    phrase = f"Bilan à vérifier : la déduction de {montant_fr(40000)} n'est pas détaillée."

    with app_test.application.app_context():
        sommes = _sommes()
        assert (sommes['total_du'], sommes['depot_deduit']) == (74520, 0)
        assert sommes['depot_a_verifier'].startswith(phrase)
        assert [ligne['montant_du'] for ligne in get_impayes()] == [74520]

    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))
    assert phrase in apercu and 'data-testid="lettre-papier"' not in apercu
    assert phrase in html.unescape(app_test.get('/relances').get_data(as_text=True))
    assert app_test.get(f'/relances/{LOC}/pdf').status_code == 302
    assert app_test.post(f'/relances/{LOC}/email').status_code == 302
    assert not pdfs and not envois

def test_le_commandement_ne_vise_jamais_plus_que_le_reste_du():
    from routes.locatif.relances import phrase_commandement

    phrase = phrase_commandement('habitation', {'total_restitution': 100, 'loyers_charges': 74520, 'total_du': 18520})

    assert f"les loyers et charges impayés ({montant_fr(18520)})" in phrase

_DELIVRER = "À défaut, nous ferons délivrer par commissaire de justice un commandement de payer"
EN_PLACE = {
    'habitation': _DELIVRER + " visant la clause résolutoire de votre bail (article 24 de la loi n° 89-462 du 6 juillet 1989).",
    'commercial': _DELIVRER + " visant la clause résolutoire de votre bail (article L145-41 du Code de commerce).",
    'parking': _DELIVRER + ", selon la procédure prévue à votre contrat.",
}
PARTI = "À défaut, nous saisirons le tribunal compétent pour obtenir le paiement de cette somme."
BIENS = {'habitation': ('Vide', 'Appartement'), 'commercial': ('Commercial 3-6-9', 'Local commercial'),
         'parking': ('Vide', 'Parking')}

@pytest.mark.parametrize('parti', [True, False], ids=['parti', 'en_place'])
@pytest.mark.parametrize('bien', list(BIENS))
def test_la_mise_en_demeure_d_un_parti_n_annonce_aucun_commandement(app_test, db_test, envois, pdfs, monkeypatch,
                                                                    bien, parti):
    from routes.locatif import relances

    _semer(db_test, 76000, parti=parti)
    for mois in ('01', '03'):
        _inserer(db_test, 'flux_financiers', {
            'id_transaction': f'F-{mois}', 'id_locataire': LOC, 'mois_facturation': f'2026-{mois}',
            'loyer_hc_appele': 70000, 'charges_appelees': 6000, 'total_appele': 76000, 'total_encaisse_reel': 0})
    _ecrire(db_test, "UPDATE biens SET regime_location = ?, type_lot = ?", BIENS[bien])

    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))
    app_test.get(f'/relances/{LOC}/pdf')
    app_test.post(f'/relances/{LOC}/email')
    _ecrire(db_test, "DELETE FROM communications")
    monkeypatch.setattr(relances, 'rendre_template_email', lambda *_a, **_k: None)
    app_test.post(f'/relances/{LOC}/email')

    lettre = apercu.split('data-testid="lettre-papier"', 1)[1].split('class="lp-pied"', 1)[0]
    canaux = [lettre, html.unescape(pdfs[0]), _corps(envois[0]), _corps(envois[1])]
    attendue, autre = (PARTI, EN_PLACE[bien]) if parti else (EN_PLACE[bien], PARTI)
    for texte in canaux:
        assert attendue in texte and autre not in texte
        assert ('Fonds de Solidarité pour le Logement' in texte) is (bien == 'habitation')
        if parti:
            assert not any(mot in texte.lower() for mot in ('clause résolutoire', 'commandement', 'votre bail'))

@pytest.mark.parametrize('cas', ['regularisation_deja_reglee', 'reglee_rien_d_autre_du', 'versement_partiel',
                                 'virement_rapproche', 'regularisation_en_sa_faveur'])
def test_le_courriel_par_le_modele_dit_le_meme_total(app_test, db_test, envois, cas):
    semis, total = CAS[cas][0], CAS[cas][1]
    _semer(db_test, **semis)

    assert app_test.post(f'/relances/{LOC}/email').status_code == 302

    corps = _corps(envois[0])
    assert re.sub(r'\s', ' ', montant_fr(total)) in re.sub(r'\s', ' ', corps)
    if cas == 'reglee_rien_d_autre_du':
        assert 'régularisation des charges de 2026' in corps

def test_une_regularisation_seule_est_listee_avec_son_motif(app_test, db_test):
    from db.gestion import get_palier_impaye
    from db.loyers import get_impayes
    from routes.locatif.relances import restitution_seule

    _semer(db_test, **CAS['reglee_rien_d_autre_du'][0])

    with app_test.application.app_context():
        ligne, = get_impayes()
        assert (ligne['montant_du'], ligne['nb_mois'], ligne['mois_concernes']) == (
            15000, 0, 'régularisation des charges de 2026')
        assert get_palier_impaye(LOC)['motif'] == 'Régularisation des charges due, aucune relance faite'
        assert restitution_seule(_sommes()) is False

def test_une_regularisation_n_est_jamais_une_restitution_seule():
    from routes.locatif.relances import restitution_seule

    sommes = {'nb_mois': 0, 'arriere_ouverture': 0, 'total_restitution': 100}

    assert restitution_seule(sommes) is True
    assert restitution_seule({**sommes, 'regularisation': {'montant': 100, 'annee': 2026}}) is False

@pytest.mark.parametrize('montant, statut, dit', [(15000, 'rapproche', True), (-15000, 'rapproche', False),
                                                  (15000, 'ignore', False)], ids=['credit', 'debit', 'ignore'])
def test_un_virement_rapproche_se_dit_a_l_ecran_jamais_sur_la_lettre(app_test, db_test, envois, pdfs, monkeypatch,
                                                                     montant, statut, dit):
    from routes.locatif import relances

    monkeypatch.setattr(relances, 'rendre_template_email', lambda *_a, **_k: None)
    semis = CAS['virement_rapproche'][0]
    _semer(db_test, **{**semis, 'virement': (montant, statut)})
    phrase = (f"Un virement reçu de {montant_fr(15000)} est rapproché de cette régularisation, mais il n'est pas compté "
              "ici : vérifiez qu'elle n'est pas déjà payée.")

    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))
    app_test.get(f'/relances/{LOC}/pdf')
    app_test.post(f'/relances/{LOC}/email')
    solde = html.unescape(app_test.get(f'/locataires/{LOC}/sortie?date_sortie={DEPART}').get_data(as_text=True))

    hors_lettre, lettre = apercu.split('data-testid="lettre-papier"', 1)
    assert (phrase in hors_lettre) is dit and (phrase in solde) is dit
    annonce = 'est rapproché de cette régularisation'
    assert (annonce in hors_lettre) is dit and (annonce in solde) is dit
    assert 'virement' not in lettre.split('class="lp-pied"', 1)[0]
    assert 'virement reçu' not in html.unescape(pdfs[0]) and 'virement reçu' not in _corps(envois[0])

@pytest.mark.parametrize('virement, paye, ligne, annule, reste, dit', [
    (5000, 5000, 'L1', '', 10000, False), (5000, 5000, 'L1', '2026-05-04', 15000, True), (15000, 10000, None, '', 5000, True),
], ids=['note', 'annule', 'note_a_la_main_pour_moins'])
def test_un_virement_note_comme_paiement_est_compte_et_ne_s_annonce_plus(app_test, db_test, virement, paye, ligne, annule, reste,
                                                                         dit):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte

    _semer(db_test, **{**REGLEE_SEULE, 'virement': (virement, 'rapproche')})
    _inserer(db_test, 'regularisation_paiements', {
        'id_reg': f'REG-2026-{LOC}', 'date_paiement': '2026-05-02', 'sens': 'recu', 'montant': paye, 'moyen': 'Virement',
        'id_ligne_bancaire': ligne, 'date_annulation': annule})

    with app_test.application.app_context():
        assert (_sommes()['total_du'], -calculer_solde_tout_compte(LOC, DEPART)['synthese']['solde_final']) == (reste, reste)
    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))
    assert ('est rapproché de cette régularisation' in apercu) is dit
    assert (f"Reste de la r{REGUL[1:]}" in apercu) is (not annule) and (REGUL in apercu) is bool(annule)

@pytest.mark.parametrize('dite_a_part', [None, 15000], ids=['question_ouverte', 'repondue'])
def test_la_question_du_solde_retient_aussi_la_lettre(app_test, db_test, envois, pdfs, dite_a_part):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte

    _semer(db_test, **{**REGLEE_SEULE, 'restitution': {
        'retenue_autres': 15000, 'deductions': 15000, 'montant_restitue': 41000, 'statut': 'Restitué',
        'regularisation_dite_a_part': dite_a_part}})
    ouverte = dite_a_part is None

    with app_test.application.app_context():
        sommes, synthese = _sommes(), calculer_solde_tout_compte(LOC, DEPART)['synthese']
    assert sommes['depot_a_verifier'] == (synthese['question'] or '') and bool(synthese['question']) is ouverte
    assert (sommes['total_du'], synthese['solde_final']) == (15000, None if ouverte else -15000)

    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))
    app_test.get(f'/relances/{LOC}/pdf')
    app_test.post(f'/relances/{LOC}/email')
    assert ('data-testid="lettre-papier"' in apercu) is not ouverte
    liste = html.unescape(app_test.get('/relances').get_data(as_text=True))
    for page in (apercu, liste):
        assert ('« Autres retenues »' in page) is ouverte and (f'/locataires/{LOC}/sortie/bilan' in page) is ouverte
    assert (len(pdfs), len(envois)) == ((0, 0) if ouverte else (1, 1))

def test_rien_a_reclamer_la_question_du_solde_ne_cree_pas_de_relance(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_impayes

    _semer(db_test, **{**REGLEE_SEULE, 'restitution': {
        'retenue_autres': 15000, 'deductions': 15000, 'montant_restitue': 41000, 'statut': 'En cours'}})

    with app_test.application.app_context():
        assert (_sommes()['total_du'], _sommes()['depot_a_verifier'], get_impayes()) == (0, '', [])

@pytest.mark.parametrize('cas, parts', [
    ('regularisation_deja_reglee', (74520, [('régularisation des charges', 6000), ('dépôt de garantie déduit', -56000)])),
    ('versement_partiel', (0, [('régularisation des charges', 15000), ('versé en trop', -10000)])),
    ('locataire_en_place', (74520, [])),
])
def test_le_journal_du_contentieux_fait_le_montant_ouvert(app_test, db_test, cas, parts):
    _semer(db_test, **CAS[cas][0])
    loyers, autres = parts
    total = CAS[cas][1]
    assert loyers + sum(v for _, v in autres) == total

    assert app_test.post(f'/contentieux/{LOC}/ouvrir').status_code == 302

    conn = sqlite3.connect(db_test)
    try:
        journal, = conn.execute("SELECT description FROM actions_contentieux").fetchone()
    finally:
        conn.close()
    suite = ''.join(f", {libelle} : {montant_fr(v)}" for libelle, v in autres)
    assert journal == (f"Dossier ouvert — montant dû : {montant_fr(total)} (loyers et charges échus : {montant_fr(loyers)}, "
                       f"arriéré antérieur : {montant_fr(0)}, à restituer : {montant_fr(0)}{suite})")

_SEULE = "la régularisation des charges de 2026 du bien situé 1 rue Fictive reste à payer :"

def _a_plat(page):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', page)))

def _sujet(message):
    import email
    from email.header import decode_header, make_header
    return str(make_header(decode_header(email.message_from_string(message)['Subject'])))

@pytest.mark.parametrize('niveau, objet, debut, fin', [
    (1, "Rappel — régularisation des charges de 2026", "Sauf erreur de notre part, ", "dans les meilleurs délais"),
    (2, "Relance — régularisation des charges de 2026", "Sauf erreur de notre part, ", "sans délai"),
    (3, "Mise en demeure de payer — régularisation des charges de 2026", "Sauf erreur de notre part, ", "huit jours"),
], ids=['niveau_1', 'niveau_2', 'niveau_3'])
def test_un_parti_qui_ne_doit_que_sa_regularisation_ne_lit_jamais_loyer(app_test, db_test, envois, pdfs,
                                                                         niveau, objet, debut, fin):
    from routes.locatif.relances import ajouter_communication

    _semer(db_test, **CAS['reglee_rien_d_autre_du'][0])
    with app_test.application.app_context():
        for rang in range(1, niveau):
            ajouter_communication(id_locataire=LOC, type_communication='Relance email', objet='x', contenu='x',
                                  destinataire='preneur@example.test', envoye_par='bailleur@example.test',
                                  date_communication=f'2026-0{rang}-05', statut='Envoyé')

    apercu = app_test.get(f'/relances/{LOC}').get_data(as_text=True)
    app_test.get(f'/relances/{LOC}/pdf')
    app_test.post(f'/relances/{LOC}/email')

    lettre = _a_plat('<p' + apercu.split('data-testid="lettre-papier"', 1)[1].split('class="lp-pied"', 1)[0])
    pdf = _a_plat(pdfs[0]).split('Objet', 1)[1]
    courriel = re.sub(r'\s+', ' ', f"{_sujet(envois[0])} {_corps(envois[0])}")
    for texte in (lettre, pdf, courriel):
        assert objet in texte and debut + _SEULE in texte and fin in texte
        assert re.sub(r'\s', ' ', montant_fr(15000)) in texte
        assert 'loyer' not in texte.lower() and 'commandement' not in texte.lower()
        if niveau == 3:
            assert PARTI in texte and 'Fonds de Solidarité pour le Logement' in texte

def test_un_parti_qui_doit_aussi_un_loyer_garde_les_textes_d_aujourd_hui(app_test, db_test, envois, pdfs):
    _semer(db_test, **CAS['regularisation_deja_reglee'][0])

    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))
    app_test.get(f'/relances/{LOC}/pdf')
    app_test.post(f'/relances/{LOC}/email')

    assert 'Objet : Rappel — loyer impayé' in apercu and 'Objet : Rappel — loyer impayé' in html.unescape(pdfs[0])
    assert _sujet(envois[0]).startswith('Rappel de paiement')

@pytest.mark.parametrize('change, seule', [
    ({}, True), ({'nb_mois': 1}, False), ({'arriere_ouverture': 100}, False), ({'total_restitution': 100}, False),
    ({'regularisation': None}, False), ({'regularisation': {'montant': -100, 'annee': 2026}}, False),
])
def test_la_regularisation_seule(change, seule):
    from routes.locatif.relances import regularisation_seule

    sommes = {'nb_mois': 0, 'arriere_ouverture': 0, 'total_restitution': 0, 'regularisation': {'montant': 100, 'annee': 2026}}

    assert regularisation_seule({**sommes, **change}) is seule

_RETENUE = "Régularisation de {} non réclamée : envoyez d'abord le décompte."
_A_REFAIRE = (f"Régularisation à refaire : elle compte {montant_fr(12000)} de provisions, les loyers en donnent {montant_fr(6000)} "
              "jusqu'au 31/03/2026. Son montant n'est pas compté dans cette relance.")

@pytest.mark.parametrize('envoi, jour, reclamee', [
    ('2026-04-10', '2026-05-09', False), ('2026-04-10', '2026-05-10', True),
    ('2026-01-31', '2026-02-27', False), ('2026-01-31', '2026-02-28', True),
], ids=['veille', 'jour', 'veille_fin_de_mois', 'fin_de_mois'])
def test_la_regularisation_se_reclame_un_mois_apres_l_envoi(app_test, db_test, envoi, jour, reclamee):
    from datetime import date
    from services.annees_regularisation import regularisation_reclamee

    _semer(db_test, 74520, regul=(6000, 'A régulariser', envoi))
    with app_test.application.app_context():
        regul, phrase = regularisation_reclamee(LOC, 2026, {'depart': DEPART, 'motif': None, 'date_fin': None}, date.fromisoformat(jour))

    if reclamee:
        assert (regul['montant'], regul['annee'], phrase) == (6000, 2026, '')
    else:
        des_le = {'2026-04-10': '10/05/2026', '2026-01-31': '28/02/2026'}[envoi]
        assert (regul, phrase) == (None, f"Régularisation de {montant_fr(6000)} non réclamée avant le {des_le}, un mois après "
                                         "l'envoi du décompte.")

@pytest.mark.parametrize('semis, phrase, total', [
    (CAS['decompte_pas_envoye'][0], _RETENUE.format(montant_fr(6000)), 18520),
    (CAS['pas_envoyee_rien_d_autre_du'][0], _RETENUE.format(montant_fr(15000)), 0),
    ('a_refaire', _A_REFAIRE, 18520),
], ids=['avec_un_loyer', 'seule', 'a_refaire'])
def test_l_ecran_dit_ce_qui_n_est_pas_reclame_jamais_la_lettre(app_test, db_test, envois, pdfs, semis, phrase, total):
    from db.loyers import get_impayes

    a_refaire = semis == 'a_refaire'
    _semer(db_test, **(CAS['decompte_pas_envoye'][0] if a_refaire else semis))
    if a_refaire:
        _ecrire(db_test, "UPDATE regularisations_charges SET charges_appelees_modifiee_manuellement = 0")

    with app_test.application.app_context():
        assert [ligne['montant_du'] for ligne in get_impayes()] == ([total] if total else [])
    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))
    liste = html.unescape(app_test.get('/relances').get_data(as_text=True))
    app_test.get(f'/relances/{LOC}/pdf')
    app_test.post(f'/relances/{LOC}/email')

    assert phrase in apercu and phrase in liste
    if total:
        assert 'data-testid="relances-regul-retenue"' not in liste
        for texte in (apercu.split('data-testid="lettre-papier"', 1)[1], html.unescape(pdfs[0]), _corps(envois[0])):
            assert 'égularisation' not in texte.split('class="lp-pied"', 1)[0]
    else:
        assert 'Aucun impayé en cours.' in liste and 'data-testid="relances-regul-retenue"' in liste
        assert 'data-testid="lettre-papier"' not in apercu and not pdfs and not envois

def test_un_depot_a_verifier_ne_cache_pas_la_regularisation_pas_reclamee(app_test, db_test):
    _semer(db_test, 74520, restitution={'deductions': 40000, 'montant_restitue': 16000, 'statut': 'En cours'},
           regul=(6000, 'A régulariser', ''))

    apercu = html.unescape(app_test.get(f'/relances/{LOC}').get_data(as_text=True))

    assert 'data-testid="relance-depot-a-verifier"' in apercu and _RETENUE.format(montant_fr(6000)) in apercu

def test_une_regularisation_reclamee_ne_dit_rien_de_plus(app_test, db_test):
    _semer(db_test, **CAS['regularisation_due'][0])

    for adresse in ('/relances', f'/relances/{LOC}'):
        assert 'regul-retenue"' not in app_test.get(adresse).get_data(as_text=True)

def test_la_liste_dit_somme_a_restituer_quand_la_regularisation_est_en_sa_faveur(app_test, db_test, envois):
    from db.loyers import get_impayes

    _semer(db_test, 74520, encaisse=74520, depot=0, regul=(-2000, 'A régulariser', ''))
    _inserer(db_test, 'flux_financiers', {
        'id_transaction': 'F-03', 'id_locataire': LOC, 'mois_facturation': '2026-03', 'loyer_hc_appele': 0,
        'charges_appelees': 0, 'total_appele': 0, 'total_encaisse_reel': -10000, 'date_encaissement': '2026-03-10'})

    with app_test.application.app_context():
        ligne, = get_impayes()
    assert (ligne['montant_du'], ligne['mois_concernes']) == (8000, 'somme à restituer')

    app_test.post(f'/relances/{LOC}/email')
    assert 'régularisation des charges de 2026' in _corps(envois[0])
