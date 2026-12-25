"""Documentation retirée de la version publique."""
import html
import re

import pytest
from bs4 import BeautifulSoup

from db.loyers import generer_flux_mensuels
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire, _solde
from tests.test_preavis_motifs import _formulaire
from tests.test_v11_retenue_depot import _partir

PROVISION = 'Provision sur charges, en attendant les comptes de la copropriété'
AIDE_QUESTION = ("Répondez « Oui » si la lettre donne l'adresse du logement et demande le préavis d'un mois pour la zone tendue "
                 "ou la loi Alur, même sans justificatif joint.")
MOTIFS_LOI = ("Motifs prévus par la loi : logement en zone tendue, premier emploi, mutation, perte d'emploi ou nouvel emploi "
              "après une perte d'emploi, santé avec certificat médical, violences dans le couple ou sur un enfant, RSA ou AAH, "
              "logement social attribué.")
FICHE = f'/locataires/{LOC}/modifier'
SORTIE = f'/locataires/{LOC}/sortie'
BILAN = f'/locataires/{LOC}/sortie/bilan'
LETTRE = f'/dg/{LOC}/lettre'
APERCU = f'/dg/{LOC}/apercu'

def _net(texte):
    return re.sub(r'\s+', ' ', texte.replace('\xa0', ' ').replace('\u202f', ' ')).strip()

def _plat(page):
    return _net(html.unescape(re.sub(r'<[^>]+>', ' ', page)))

def _soupe(app_test, adresse):
    return BeautifulSoup(app_test.get(adresse).get_data(as_text=True), 'html.parser')

def _bail(db_test, *, regime='Vide', type_lot='Appartement', zone_tendue=0, fin='2032-12-31', conge_l='', conge_b='',
          loyer=80000, charges=10000, statut='Actif', entree='2025-01-01', depot=80000):
    _locataire(db_test, loyer=loyer, charges=charges, fin=fin, statut=statut, entree=entree, zone_tendue=zone_tendue,
               depot=depot)
    _executer(db_test, "UPDATE biens SET regime_location = ?, type_lot = ?", (regime, type_lot))
    _executer(db_test, "UPDATE locataires SET date_conge_locataire = ?, date_conge_bailleur = ?", (conge_l, conge_b))

def _champs_de_la_fiche(app_test, **changes):
    """Documentation retirée de la version publique."""
    return dict(_formulaire(app_test), **changes)

def _enregistrer_la_fiche(app_test, **changes):
    """Documentation retirée de la version publique."""
    with app_test.session_transaction() as session:
        session.pop('_flashes', None)
    app_test.post(FICHE, data=_champs_de_la_fiche(app_test, **changes))
    with app_test.session_transaction() as session:
        return [(categorie, _net(texte)) for categorie, texte in session.get('_flashes', [])]

def _messages_du_conge(messages):
    return [(c, t) for c, t in messages if 'ongé' in t or 'préavis' in t or 'art. 15' in t.lower()]

def test_le_libelle_d_un_mois_dit_le_motif_prevu_par_la_loi():
    from db.fin_loyer import LIBELLES_MOTIFS
    assert LIBELLES_MOTIFS['un_mois'] == 'Un mois : la lettre donne et justifie un motif prévu par la loi'
    assert LIBELLES_MOTIFS['trois_mois'] == 'Trois mois : la lettre ne donne pas de motif'

def test_vide_en_zone_tendue_l_aide_et_les_motifs(app_test, db_test):
    _bail(db_test, zone_tendue=1)
    champs = _champs_de_la_fiche(app_test, date_conge_locataire='2027-01-10')
    page = BeautifulSoup(app_test.post(FICHE, data=champs).get_data(as_text=True), 'html.parser')
    question = page.find(id='question_motif')
    assert _net(question.find('legend').get_text()) == 'La lettre précise-t-elle son motif et le justifie-t-elle ?'
    assert AIDE_QUESTION in _net(question.get_text())
    assert MOTIFS_LOI in _net(page.get_text(' '))

    app_test.post(FICHE, data=dict(champs, question_motif='oui'))
    assert _lire(db_test, "SELECT motif_fin_loyer FROM locataires")[0]['motif_fin_loyer'] == 'un_mois'
    assert MOTIFS_LOI in _net(_soupe(app_test, f'{SORTIE}?date_sortie=2027-02-10').get_text(' '))

@pytest.mark.parametrize('regime, type_lot', [('Meublé', 'Appartement'), ('Vide', 'Parking')], ids=['meuble', 'parking_seul'])
def test_les_motifs_ne_sont_pas_dits_hors_du_logement_vide(app_test, db_test, regime, type_lot):
    _bail(db_test, regime=regime, type_lot=type_lot, zone_tendue=1, conge_l='2027-01-10')
    for adresse in (FICHE, f'{SORTIE}?date_sortie=2027-02-10'):
        assert 'Motifs prévus par la loi' not in app_test.get(adresse).get_data(as_text=True)

@pytest.mark.parametrize('motif, dernier', [('un_mois', '2027-02-10'), ('trois_mois', '2027-04-10')])
def test_temoin_le_dernier_jour_du_ne_change_pas(db_test, motif, dernier):
    from db.fin_loyer import dernier_jour_du
    _bail(db_test, zone_tendue=1, conge_l='2027-01-10')
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer = ?", (motif,))
    assert dernier_jour_du(LOC, '2027-02-10')['date'] == dernier

def _lignes_des_papiers(app_test, moteur_pdf, restitue):  # noqa: F811
    """Documentation retirée de la version publique."""
    papiers = {'lettre': _plat(app_test.get(LETTRE).get_data(as_text=True))}
    assert app_test.get(f'{LETTRE}/pdf').status_code == 200
    papiers['lettre_pdf'] = _plat(moteur_pdf[-1])
    papiers['bilan'] = _plat(app_test.get(BILAN).get_data(as_text=True))
    assert app_test.get(f'{BILAN}/pdf').status_code == 200
    papiers['solde_pdf'] = _plat(moteur_pdf[-1])
    if restitue:
        papiers['recu'] = _plat(app_test.get(APERCU).get_data(as_text=True))
        assert app_test.get(f'/dg/{LOC}/pdf').status_code == 200
        papiers['recu_pdf'] = _plat(moteur_pdf[-1])
    return papiers

def _sortir(app_test, db_test, case, *, paye=61000, regul=None, statut='A régulariser', regime=None, degradations=0,
            motif=None, dossier='Restitué'):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, case, depot=80000, paye=paye, regul=regul, statut=statut, regime=regime)
    envoi = {'montant_dg': '800.00', 'retenue_loyers': case, 'retenue_degradations': f'{degradations}',
             'retenue_nettoyage': '0', 'retenue_autres': '0', 'statut': dossier, 'date_remise_cles': '2026-10-31',
             'date_restitution': '2026-11-20', 'autre_somme': '1'}
    if motif is None:
        page = app_test.get(f'/dg/{LOC}').get_data(as_text=True)
        motif = html.unescape(re.search(r'<textarea name="motif_deductions"[^>]*>(.*?)</textarea>', page, re.S).group(1))
    envoi['motif_deductions'] = motif
    app_test.post(f'/dg/{LOC}', data=envoi)

def _somme(texte_montant):
    return int(texte_montant.replace(' ', '').replace(',', ''))

def _lignes_de(rest_lignes):
    from db.depot_garantie import LIBELLES_LETTRE
    assert LIBELLES_LETTRE['retenue_loyers'] == 'Loyers et charges dus'
    return [(libelle, centimes) for libelle, centimes, _ in rest_lignes if centimes is not None]

def _rest_et_stc():
    from db.operations import calculer_solde_tout_compte
    from db.depot_virements import derniere_restitution
    return derniere_restitution(LOC), calculer_solde_tout_compte(LOC, '2026-10-31')

@pytest.mark.parametrize('case, paye, regul, degradations, lignes, net', [
    ('160.00', 61000, None, 0, [(PROVISION, 16000)], 64000),
    ('360.00', 41000, None, 0, [('Loyers et charges dus', 20000), (PROVISION, 16000)], 44000),
    ('160.00', 61000, 4000, 0, [('Loyers et charges dus', 4000), (PROVISION, 12000)], 64000),
    ('160.00', 61000, None, 90, [(PROVISION, 16000), ('Réparations locatives (dégradations)', 9000)], 55000),
], ids=['a_jour', 'loyers_dus', 'complement_a_venir', 'avec_degradations'])
def test_les_lignes_imprimees_nomment_la_provision(app_test, db_test, moteur_pdf, case, paye, regul,  # noqa: F811
                                                  degradations, lignes, net):
    from db.depot_garantie import LIBELLES_LETTRE, lignes_de_retenue, provision_a_imprimer
    _sortir(app_test, db_test, case, paye=paye, regul=regul, degradations=degradations, motif=PROVISION)
    rest, stc = _rest_et_stc()
    assert rest['montant_restitue'] == net
    avant = dict(rest)
    provision = provision_a_imprimer(rest, stc)
    rendues = lignes_de_retenue(rest, LIBELLES_LETTRE, provision)
    assert _lignes_de(rendues) == lignes
    assert sum(centimes for _, centimes in lignes) == rest['deductions']
    assert rest == avant

    for nom, texte in _lignes_des_papiers(app_test, moteur_pdf, True).items():
        assert PROVISION in texte, nom
        if not any(libelle == 'Loyers et charges dus' for libelle, _ in lignes):
            for ligne_des_loyers in ('— Loyers et charges dus', 'Retenue — loyers et charges dus',
                                     'Retenue loyers et charges dus', 'Loyers et charges dus :'):
                assert ligne_des_loyers not in texte, (nom, ligne_des_loyers)

@pytest.mark.parametrize('case, paye, motif_attendu', [
    ('160.00', 61000, PROVISION),
    ('360.00', 41000, f'Loyers et charges dus : 200,00 € — {PROVISION}'),
])
def test_le_motif_du_logiciel_suit_et_la_base_ne_change_pas(app_test, db_test, case, paye, motif_attendu):
    envoye = f"Loyers et charges dus : {case.replace('.', ',')} € — {PROVISION}"
    _sortir(app_test, db_test, case, paye=paye, motif=envoye)
    en_base = _lire(db_test, "SELECT motif_deductions FROM restitutions_dg ORDER BY rowid DESC LIMIT 1")[0]['motif_deductions']
    assert _net(en_base) == envoye
    page = _plat(app_test.get(LETTRE).get_data(as_text=True))
    assert f'Détail des retenues : {motif_attendu}' in page
    assert _lire(db_test, "SELECT motif_deductions FROM restitutions_dg ORDER BY rowid DESC LIMIT 1")[0][
        'motif_deductions'] == en_base

def test_le_motif_retouche_par_le_bailleur_sort_tel_quel(app_test, db_test):
    saisi = 'Loyers et charges dus : 160,00 € (voir notre courrier)'
    _sortir(app_test, db_test, '160.00', motif=saisi)
    assert f'Détail des retenues : {saisi}' in _plat(app_test.get(LETTRE).get_data(as_text=True))

def test_motif_a_imprimer_est_une_regle_de_texte():
    from db.depot_garantie import motif_a_imprimer
    rest = {'retenue_loyers': 16000, 'motif_deductions': (
        'Loyers impayés : 160,00 € (dont régularisation des charges de 2026 : 40,00 €) — Dégradations : 90,00 € — '
        + PROVISION)}
    assert _net(motif_a_imprimer(rest, 12000)) == f'Loyers impayés : 40,00 € — Dégradations : 90,00 € — {PROVISION}'
    assert motif_a_imprimer(rest, 0) == rest['motif_deductions']

def test_le_recu_sans_motif_ne_dit_jamais_provision(app_test, db_test):
    _sortir(app_test, db_test, '160.00', motif='')
    texte = _plat(app_test.get(APERCU).get_data(as_text=True))
    assert 'loyers et charges dus' in texte
    assert 'provision' not in texte.lower()

@pytest.mark.parametrize('case, regul, statut, regime, motif', [
    ('160.00', 16000, 'Régularisé', None, None),
    ('160.00', None, 'A régulariser', 'Commercial 3-6-9', 'Gardés en provision.'),
], ids=['regularise', 'commercial'])
def test_sans_provision_permise_les_papiers_ne_changent_pas(app_test, db_test, case, regul, statut, regime, motif):
    from db.depot_garantie import provision_a_imprimer
    _sortir(app_test, db_test, case, regul=regul, statut=statut, regime=regime, motif=motif)
    rest, stc = _rest_et_stc()
    assert rest['montant_restitue'] == 64000 and provision_a_imprimer(rest, stc) == 0
    assert PROVISION not in _plat(app_test.get(f'{LETTRE}?retenue_choisie=1').get_data(as_text=True))

def test_apres_le_virement_du_reste_la_lettre_montre_la_ligne_d_origine(app_test, db_test, moteur_pdf):  # noqa: F811
    _sortir(app_test, db_test, '160.00', motif=PROVISION)
    app_test.post(f'/dg/{LOC}/virement-du-reste', data={
        'montant': '100.00', 'date_virement': '2026-12-01', 'date_approbation': '2026-11-25', 'reste_affiche': '16000'})
    assert len(_lire(db_test, "SELECT 1 FROM depot_virements")) == 1
    for nom, texte in _lignes_des_papiers(app_test, moteur_pdf, True).items():
        assert PROVISION in texte and '160,00 €' in texte, nom
    lettre = _plat(app_test.get(LETTRE).get_data(as_text=True))
    assert 'Reste rendu le 01/12/2026' in lettre and '740,00 €' in lettre

def test_solde_incalculable_les_papiers_sortent_comme_avant(app_test, db_test, moteur_pdf, monkeypatch):  # noqa: F811
    _sortir(app_test, db_test, '160.00', motif='Gardés en provision.')
    import routes.locataires
    import routes.locatif.dg

    def _panne(*_args, **_kwargs):
        raise RuntimeError('solde indisponible')

    monkeypatch.setattr(routes.locatif.dg, 'solde_tout_compte_pour_alerte', lambda *a, **k: None)
    monkeypatch.setattr(routes.locataires, 'calculer_solde_tout_compte', _panne)
    for adresse in (LETTRE, APERCU, BILAN):
        assert PROVISION not in _plat(app_test.get(adresse).get_data(as_text=True))
    for adresse in (f'{LETTRE}/pdf', f'/dg/{LOC}/pdf'):
        assert app_test.get(adresse).status_code == 200
        assert PROVISION not in _plat(moteur_pdf[-1])
    assert app_test.get(f'{BILAN}/pdf').status_code == 302

def test_le_solde_et_le_code_de_verification_ne_bougent_pas(app_test, db_test, moteur_pdf, monkeypatch):  # noqa: F811
    _sortir(app_test, db_test, '160.00', motif='Gardés en provision.')
    import pdf_service
    import routes.locatif.dg
    vrai, codes = pdf_service.calculer_code_verification, []

    def _espion(donnees, cle):
        codes.append({k: v for k, v in donnees.items() if k != 'date_generation'})
        return vrai(donnees, cle)

    monkeypatch.setattr(pdf_service, 'calculer_code_verification', _espion)
    assert app_test.get(f'{LETTRE}/pdf').status_code == 200
    solde = _solde('2026-10-31')['synthese']['solde_final']
    monkeypatch.setattr(routes.locatif.dg, 'solde_tout_compte_pour_alerte', lambda *a, **k: None)
    assert app_test.get(f'{LETTRE}/pdf').status_code == 200
    assert len(codes) == 4 and all(code == codes[0] for code in codes) and codes[0]['montant_restitue'] == 640.0
    assert _solde('2026-10-31')['synthese']['solde_final'] == solde

def test_lignes_de_retenue_a_deux_arguments_inchange():
    from db.depot_garantie import LIBELLES_LETTRE, lignes_de_retenue
    rest = {'retenue_loyers': 16000, 'retenue_degradations': 9000, 'retenue_nettoyage': 0, 'retenue_autres': 0,
            'deductions': 25000, 'motif_deductions': 'Motif tapé'}
    assert lignes_de_retenue(rest, LIBELLES_LETTRE) == [
        ('Loyers et charges dus', 16000, ''), ('Réparations locatives (dégradations)', 9000, ''),
        ('Retenues sur dépôt', None, 'Motif tapé')]

CLES = 'Date réelle de remise des clés / libération du logement.'
COMMERCIAL = ("Date d'effet du congé, ou de l'accord qui met fin au bail, pas le jour des clés : attendez cette date pour "
              "enregistrer la sortie.")
PRECAIRE = 'Fin du bail, pas le jour des clés.'
SANS_CONGE = ("Aucun congé sur sa fiche : le loyer s'arrête à la date de sortie. Vous avez reçu sa lettre ? Tapez d'abord sa "
              "date sur la fiche.")
DECES_SANS = 'Si personne ne reprend le bail, tapez le jour du décès, sans saisir de congé.'
DECES_AVEC = ('Si personne ne reprend le bail, tapez le jour du décès et choisissez « Départ plus tôt accepté par le '
              'bailleur », à cette même date.')

def _ecran_de_sortie(app_test):
    return _plat(app_test.get(f'{SORTIE}?date_sortie=2027-02-10').get_data(as_text=True))

@pytest.mark.parametrize('regime, type_lot, phrase', [
    ('Vide', 'Appartement', CLES), ('Meublé', 'Appartement', CLES), ('Commercial 3-6-9', 'Local commercial', COMMERCIAL),
    ('Précaire', 'Local commercial', PRECAIRE), ('Vide', 'Parking', CLES),
], ids=['vide', 'meuble', 'commercial', 'precaire', 'parking'])
def test_la_phrase_de_la_date_suit_le_bail(app_test, db_test, regime, type_lot, phrase):
    _bail(db_test, regime=regime, type_lot=type_lot)
    page = _ecran_de_sortie(app_test)
    assert phrase in page
    assert all(autre not in page for autre in (CLES, COMMERCIAL, PRECAIRE) if autre != phrase)

@pytest.mark.parametrize('options, attendu', [
    ({}, True), ({'regime': 'Meublé'}, True), ({'conge_l': '2027-01-10'}, False), ({'conge_b': '2027-01-10'}, False),
    ({'statut': 'Sorti'}, False), ({'regime': 'Commercial 3-6-9', 'type_lot': 'Local commercial'}, False),
    ({'type_lot': 'Parking'}, False), ({'conge_l': '2024-01-10'}, True),
], ids=['vide', 'meuble', 'conge_locataire', 'conge_bailleur', 'sorti', 'commercial', 'parking', 'conge_d_avant_l_entree'])
def test_l_aide_sans_conge(app_test, db_test, options, attendu):
    _bail(db_test, **options)
    if options.get('conge_l') == '2024-01-10':
        _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                           " VALUES ('bien_s', ?, '2023-01-01', '2024-04-10')", (LOC,))
    page = _soupe(app_test, f'{SORTIE}?date_sortie=2027-02-10')
    aide = page.find(attrs={'data-testid': 'aide-sans-conge'})
    assert (aide is not None) is attendu
    if attendu:
        assert SANS_CONGE in _net(aide.get_text(' '))
        assert aide.find('a')['href'].endswith(FICHE)

def test_l_aide_sans_conge_se_tait_quand_l_ecran_demande_de_corriger_les_dates(app_test, db_test):
    _bail(db_test, conge_l='2024-01-10')
    page = _soupe(app_test, f'{SORTIE}?date_sortie=2027-02-10')
    assert page.find(attrs={'data-testid': 'aide-sans-conge'}) is None
    assert 'Corrigez la date fausse' in _net(page.get_text(' '))

@pytest.mark.parametrize('options, phrase', [
    ({}, DECES_SANS), ({'conge_b': '2027-01-10'}, DECES_SANS), ({'conge_l': '2024-01-10'}, DECES_SANS),
    ({'conge_l': '2027-01-10'}, DECES_AVEC), ({'regime': 'Meublé'}, None), ({'statut': 'Sorti'}, None),
], ids=['sans_conge', 'conge_bailleur', 'conge_d_avant', 'conge_locataire', 'meuble', 'sorti'])
def test_l_aide_en_cas_de_deces(app_test, db_test, options, phrase):
    _bail(db_test, **options)
    details = [d for d in _soupe(app_test, f'{SORTIE}?date_sortie=2027-02-10').find_all('details')
               if d.find('summary') and 'Locataire décédé ?' in d.find('summary').get_text()]
    assert len(details) == (0 if phrase is None else 1)
    if phrase:
        assert 'open' not in details[0].attrs and phrase in _net(details[0].get_text(' '))

def test_temoin_le_deces_tape_comme_date_de_sortie(app_test, db_test):
    _bail(db_test, charges=6000)
    generer_flux_mensuels('2027-01')
    generer_flux_mensuels('2027-02')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel = 86000, date_encaissement = '2027-01-05'"
                       " WHERE mois_facturation LIKE '2027-01%'")
    app_test.post(SORTIE, data=_envoi_du_10_mai(
        date_sortie='2027-02-10', date_proposee='2027-02-10', remise_cles='2027-02-10', dg_loyers='307.14',
        retenue_proposee='307.14', dg_montant='800.00'))
    assert _solde('2027-02-10')['synthese']['solde_final'] == 49286

TARD = 'Congé du bailleur reçu trop tard (six mois avant la fin du bail, trois en meublé) : il est nul.'
TARD_SUITE = " Si le locataire reste, videz cette date ; sinon ses loyers s'arrêtent à la fin du bail, le "
A_TEMPS = 'Congé du bailleur donné à temps : il prend effet à la fin du bail, le '

@pytest.mark.parametrize('regime, fin, conge_b, categorie, texte', [
    ('Vide', '2027-03-31', '2026-11-15', 'warning', TARD + TARD_SUITE + '31/03/2027.'),
    ('Vide', '2027-03-31', '2026-09-30', 'info', A_TEMPS + '31/03/2027.'),
    ('Vide', '2027-03-31', '2026-10-01', 'warning', TARD + TARD_SUITE + '31/03/2027.'),
    ('Vide', '2027-08-31', '2027-01-15', 'info', A_TEMPS + '31/08/2027.'),
    ('Meublé', '2027-08-31', '2027-05-31', 'info', A_TEMPS + '31/08/2027.'),
    ('Meublé', '2027-08-31', '2027-06-01', 'warning', TARD + TARD_SUITE + '31/08/2027.'),
    ('Mobilité', '2027-08-31', '2027-08-01', 'info', A_TEMPS + '31/08/2027.'),
], ids=['vide_tard', 'vide_six_mois_juste', 'vide_un_jour_de_trop', 'vide_a_temps', 'meuble_juste', 'meuble_tard', 'mobilite'])
def test_le_message_du_conge_du_bailleur(app_test, db_test, regime, fin, conge_b, categorie, texte):
    entree = {'Meublé': '2026-09-01', 'Mobilité': '2026-11-01'}.get(regime, '2024-04-01' if fin < '2027-04' else '2024-09-01')
    _bail(db_test, regime=regime, fin=fin, entree=entree)
    messages = _messages_du_conge(_enregistrer_la_fiche(app_test, date_conge_bailleur=conge_b))
    assert messages == [(categorie, texte)]

def test_les_deux_conges_le_message_s_arrete_a_nul(app_test, db_test):
    _bail(db_test, fin='2027-03-31', entree='2024-04-01')
    messages = _messages_du_conge(_enregistrer_la_fiche(
        app_test, date_conge_bailleur='2026-11-15', date_conge_locataire='2026-12-01'))
    assert messages == [('warning', TARD)]

@pytest.mark.parametrize('regime, type_lot', [('Commercial 3-6-9', 'Local commercial'), ('Vide', 'Parking')],
                         ids=['commercial', 'parking_seul'])
@pytest.mark.parametrize('champ', ['date_conge_locataire', 'date_conge_bailleur'])
def test_hors_logement_aucun_message_de_preavis(app_test, db_test, regime, type_lot, champ):
    _bail(db_test, regime=regime, type_lot=type_lot, fin='2027-03-31', entree='2018-04-01')
    for _, texte in _enregistrer_la_fiche(app_test, **{champ: '2027-03-01'}):
        assert 'préavis' not in texte.lower() and 'art. 15' not in texte.lower()

def test_conge_du_locataire_pres_du_terme_aucun_message(app_test, db_test):
    _bail(db_test, fin='2027-03-31', entree='2024-04-01')
    assert _messages_du_conge(_enregistrer_la_fiche(app_test, date_conge_locataire='2027-02-10')) == []

def test_conge_anticipe_du_locataire_mot_pour_mot(app_test, db_test):
    _bail(db_test, fin='2027-08-31', entree='2024-09-01')
    assert _messages_du_conge(_enregistrer_la_fiche(app_test, date_conge_locataire='2027-01-15')) == [
        ('info', 'ℹ Congé anticipé : fin de préavis le 15/04/2027, soit 138 jours avant la fin du bail. Le locataire devra '
                 "payer le loyer jusqu'à la fin du préavis.")]

def test_temoin_le_conge_tardif_arrete_les_loyers_a_la_fin_du_bail(db_test):
    _bail(db_test, fin='2027-03-31', conge_b='2026-11-15')
    generer_flux_mensuels('2027-04')
    assert _lire(db_test, "SELECT 1 FROM flux_financiers WHERE mois_facturation LIKE '2027-04%'") == []
    _executer(db_test, "UPDATE locataires SET date_conge_bailleur = ''")
    generer_flux_mensuels('2027-04')
    flux, = _lire(db_test, "SELECT loyer_hc_appele + charges_appelees AS total FROM flux_financiers"
                           " WHERE mois_facturation LIKE '2027-04%'")
    assert flux['total'] == 90000

@pytest.mark.parametrize('regime, type_lot, fin, conge_b, attendu', [
    ('Vide', 'Appartement', '2027-03-31', '2026-11-15', ['Congé du bailleur reçu trop tard : il est nul si le locataire reste (art. 15 I)']),
    ('Meublé', 'Appartement', '2027-08-31', '2027-06-01',
     ['Congé du bailleur reçu trop tard : il est nul si le locataire reste (art. 25-8 I)']),
    ('Mobilité', 'Appartement', '2027-08-31', '2027-08-01', []),
    ('Vide', 'Parking', '2027-03-31', '2026-11-15', []),
    ('Vide', 'Appartement', '2027-03-31', '2026-09-30', []),
], ids=['vide', 'meuble', 'mobilite', 'parking_seul', 'a_temps'])
def test_le_point_conge_bailleur_tardif(db_test, regime, type_lot, fin, conge_b, attendu):
    from db.gestion import analyser_fin_bail
    _bail(db_test, regime=regime, type_lot=type_lot, fin=fin, entree='2026-09-01', conge_b=conge_b)
    fiche, = _lire(db_test, "SELECT * FROM locataires")
    assert [p['texte'] for p in analyser_fin_bail(fiche)['points'] if p['code'] == 'conge_bailleur_tardif'] == attendu

@pytest.mark.parametrize('type_lot, conge_b, attendu', [
    ('Appartement', '2026-11-15', "Un congé bailleur est posé au 15/11/2026 : reçu trop tard, il est nul. Si le locataire "
                                  "reste, videz cette date sur sa fiche, puis revenez ici."),
    ('Appartement', '2026-09-30', 'Un congé bailleur est posé au 2026-09-30 : le bail ne sera pas reconduit tacitement.'),
    ('Parking', '2026-11-15', 'Un congé bailleur est posé au 2026-11-15 : le bail ne sera pas reconduit tacitement.'),
], ids=['tard', 'a_temps', 'parking_seul'])
def test_le_refus_de_la_reconduction(app_test, db_test, type_lot, conge_b, attendu):
    from routes.baux import _calculer_eligibilite_reconduction_tacite
    _bail(db_test, type_lot=type_lot, fin='2027-03-31', conge_b=conge_b)
    fiche, = _lire(db_test, "SELECT * FROM locataires")
    assert _calculer_eligibilite_reconduction_tacite(fiche, {'date_fin': '2027-03-31'}) == (False, attendu)

def test_la_fiche_dit_la_reception_et_les_delais_des_logements(app_test, db_test):
    _bail(db_test)
    page = _plat(app_test.get(FICHE).get_data(as_text=True))
    assert "Date à laquelle le locataire l'a reçu" in page
    assert 'Délais légaux (logements) :' in page
    assert 'Local commercial ou parking loué seul : voyez le contrat.' in page

@pytest.mark.parametrize('adresse', [f'{SORTIE}?date_sortie=2027-02-10', f'/dg/{LOC}'], ids=['sortie', 'depot'])
def test_l_aide_de_la_retenue_dit_la_copropriete(app_test, db_test, adresse):
    _bail(db_test)
    assert ('la provision gardée en attendant les comptes de la copropriété (logement en copropriété seulement, 20 % du '
            'dépôt au plus)') in _plat(app_test.get(adresse).get_data(as_text=True))

def test_la_regularisation_reste_a_faire(app_test, db_test):
    _bail(db_test, statut='Actif')
    for adresse in (f'{SORTIE}?date_sortie=2027-02-10', BILAN):
        page = _plat(app_test.get(adresse).get_data(as_text=True))
        assert 'délai raisonnable' not in page
        assert "Elle reste à faire dès que les comptes de l'année sont connus." in page

def test_sans_restitution_aucune_provision_a_nommer(db_test):
    from routes.locatif.dg import _provision_du_papier
    assert (_provision_du_papier(LOC, None), _provision_du_papier(LOC, {})) == (0, 0)

def test_date_de_sortie_illisible_le_recu_sort_sans_la_provision(app_test, db_test, moteur_pdf, monkeypatch):  # noqa: F811
    from db.depot_garantie import provision_a_imprimer
    _sortir(app_test, db_test, '160.00', motif='Gardés en provision.')

    def panne(id_locataire):
        raise RuntimeError('panne fictive')
    with monkeypatch.context() as remplacement:
        remplacement.setattr('db.operations.date_sortie_proposee', panne)
        assert app_test.get(f'/dg/{LOC}/pdf').status_code == 200
    assert PROVISION not in _plat(moteur_pdf[-1])
    rest = _lire(db_test, "SELECT * FROM restitutions_dg ORDER BY rowid DESC LIMIT 1")[0]
    assert provision_a_imprimer(rest, {'bilan_flux': {}}) == 0
