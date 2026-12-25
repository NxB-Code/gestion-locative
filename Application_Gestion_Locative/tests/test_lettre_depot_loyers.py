"""Documentation retirée de la version publique."""
import html
import re

import pytest

from db.loyers import generer_flux_mensuels
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import LOC, _creer, _envoi_du_10_mai, _executer, _lire, _locataire, _solde, _texte

LETTRE, PDF, APERCU, BILAN = (f'/dg/{LOC}/lettre', f'/dg/{LOC}/lettre/pdf', f'/dg/{LOC}/apercu', f'/locataires/{LOC}/sortie/bilan')
DEPART = '2026-04-30'
MANQUE = "refusée : loyer non créé avant la sortie (mai 2026, juin 2026). Créez-le ici, ou indiquez qu'aucun loyer n'est dû."
TROP = 'Loyers et charges restant dus : 1 095,00 €. La restitution enregistrée en retient 0,00 € : 640,00 € seraient rendus en trop.'

def _t(reponse):
    return re.sub(r'\s+', ' ', _texte(reponse).replace('\xa0', ' ').replace('\u202f', ' '))

def _parti(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=64000, charges=9000, depot=64000, conge='2026-03-15')
    for mois in ('2026-01', '2026-02', '2026-03', '2026-04'):
        generer_flux_mensuels(mois)
        _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=73000, date_encaissement=? WHERE mois_facturation=?", (f'{mois}-05', mois))
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_sortie=DEPART, date_proposee=DEPART, remise_cles=DEPART, dg_montant='640.00', dg_loyers='0', retenue_proposee='0'))
    assert _lire(db_test, "SELECT montant_restitue, statut FROM restitutions_dg") == [{'montant_restitue': 64000, 'statut': 'En cours'}]

def _creer_les_deux(app_test, choix='creer'):
    for mois in ('2026-05', '2026-06'):
        app_test.post(f'/flux/sortie/{LOC}/loyer', data={'mois': mois, 'date_sortie': DEPART, 'choix': choix, 'retour': 'bilan'})

def _refusee(app_test, adresse, moteur, ancre):
    """Documentation retirée de la version publique."""
    avant = len(moteur)
    reponse = app_test.get(adresse)
    assert (reponse.status_code, reponse.headers.get('Location')) == (302, f'{BILAN}#{ancre}'), adresse
    assert len(moteur) == avant
    page = app_test.get(BILAN)
    assert f'id="{ancre}"' in page.get_data(as_text=True)
    return page

def _rend(app_test, net):
    page = app_test.get(LETTRE)
    assert page.status_code == 200 and f'Montant net à vous restituer {net} €' in _t_espace(page)

def _t_espace(reponse):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(reponse.get_data(as_text=True)))).replace('\u202f', ' ')

@pytest.mark.parametrize('adresse', [LETTRE, PDF])
def test_loyers_du_preavis_pas_crees_la_lettre_refuse_comme_le_pdf_du_solde(app_test, db_test, moteur_pdf, adresse):  # noqa: F811
    _parti(app_test, db_test)
    page = _refusee(app_test, adresse, moteur_pdf, 'mois_sans_loyer')
    texte = _t(page)
    assert 'Lettre de restitution ' + MANQUE in texte
    assert page.get_data(as_text=True).count('value="creer"') == 2 and 'Aucun loyer dû' in texte
    app_test.get(f'{BILAN}/pdf')
    solde = _t(app_test.get(BILAN))
    assert 'PDF du solde ' + MANQUE.replace('refusée', 'refusé') in solde
    pourquoi = "Le locataire doit le loyer jusqu'au 15/06/2026 : juin 2026 n'est pas créé."
    assert texte.count(pourquoi) == solde.count(pourquoi) == 2

def test_un_seul_mois_manque_il_est_seul_nomme(app_test, db_test, moteur_pdf):  # noqa: F811
    _parti(app_test, db_test)
    _creer(app_test, '2026-05', DEPART, 'bilan')
    assert _solde(DEPART)['bilan_flux']['total_du'] == 73000
    assert 'loyer non créé avant la sortie (juin 2026)' in _t(_refusee(app_test, LETTRE, moteur_pdf, 'mois_sans_loyer'))

@pytest.mark.parametrize('statut', ['En cours', 'Litige'])
@pytest.mark.parametrize('adresse', [LETTRE, PDF])
def test_loyers_crees_retenue_pas_a_jour_la_lettre_refuse_puis_sort_corrigee(app_test, db_test, moteur_pdf, adresse, statut):  # noqa: F811
    _parti(app_test, db_test)
    _executer(db_test, "UPDATE restitutions_dg SET statut=?", (statut,))
    _creer_les_deux(app_test)
    assert _solde(DEPART)['bilan_flux']['total_du'] == 73000 + 36500
    page = _refusee(app_test, adresse, moteur_pdf, 'retenue_a_completer')
    assert "Lettre de restitution refusée : la retenue enregistrée n'est plus à jour." in _t(page)
    assert TROP + ' Corrigez la restitution avant de remettre le solde ou la lettre.' in _t(page)
    assert f'<a href="/dg/{LOC}" class="alert-link">Corrigez la restitution</a>' in page.get_data(as_text=True)
    app_test.post(f'/dg/{LOC}', data={'montant_dg': '640.00', 'retenue_loyers': '640.00', 'retenue_degradations': '0', 'retenue_nettoyage': '0',
                                      'retenue_autres': '0', 'statut': statut, 'date_remise_cles': DEPART, 'date_restitution': DEPART})
    assert _lire(db_test, "SELECT retenue_loyers r, montant_restitue m FROM restitutions_dg ORDER BY rowid DESC LIMIT 1") == [{'r': 64000, 'm': 0}]
    _rend(app_test, '0,00')
    assert app_test.get(PDF).status_code == 200
    assert _solde(DEPART)['synthese']['solde_final'] == -45500

def test_aucun_loyer_du_la_lettre_sort(app_test, db_test, moteur_pdf):  # noqa: F811
    _parti(app_test, db_test)
    _creer_les_deux(app_test, 'aucun')
    _rend(app_test, '640,00')
    assert app_test.get(PDF).status_code == 200

def test_depart_plus_tot_accepte_la_lettre_sort(app_test, db_test, moteur_pdf):  # noqa: F811
    _parti(app_test, db_test)
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer='depart_accepte', date_fin_loyer=?", (DEPART,))
    _rend(app_test, '640,00')
    assert app_test.get(PDF).status_code == 200

def test_retenue_choisie_par_le_bailleur_la_lettre_sort_sur_son_choix(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    _creer_les_deux(app_test)
    _executer(db_test, "UPDATE restitutions_dg SET retenue_loyers=30000, deductions=30000, montant_restitue=34000")
    page = _refusee(app_test, LETTRE, moteur_pdf, 'retenue_a_completer')
    lien = re.search(r'<a href="([^"]+)"[^>]*>Gardez cette retenue et ouvrez la lettre</a>', page.get_data(as_text=True)).group(1)
    assert lien == f'{LETTRE}?retenue_choisie=1'
    lettre = app_test.get(lien)
    assert lettre.status_code == 200 and 'Montant net à vous restituer 340,00 €' in _t_espace(lettre)
    pdf = re.search(rf'href="({PDF}[^"]*)"', lettre.get_data(as_text=True)).group(1)
    assert app_test.get(pdf).status_code == 200 and '340,00' in moteur_pdf[-1]
    assert _lire(db_test, "SELECT COUNT(*) n FROM restitutions_dg") == [{'n': 1}]

@pytest.mark.parametrize('adresse', [LETTRE, PDF])
def test_le_choix_ne_dispense_pas_de_creer_les_loyers(app_test, db_test, moteur_pdf, adresse):  # noqa: F811
    _parti(app_test, db_test)
    _refusee(app_test, adresse + '?retenue_choisie=1', moteur_pdf, 'mois_sans_loyer')

def test_le_choix_survit_au_blocage_de_la_penalite_et_au_moteur_absent(app_test, db_test, moteur_pdf, monkeypatch):  # noqa: F811
    import pdf_service
    from routes.locatif import dg
    _parti(app_test, db_test)
    _creer_les_deux(app_test)

    def panne(*_a, **_k):
        raise RuntimeError('panne')
    monkeypatch.setattr(dg, '_calculer_penalite_lettre', panne)
    for adresse in (LETTRE, PDF):
        apercu = app_test.get(adresse + '?retenue_choisie=1', follow_redirects=True).get_data(as_text=True)
        lien = html.unescape(re.search(r'id="lien-confirmer-sans-penalite"\s+href="([^"]+)"', apercu).group(1))
        assert app_test.get(lien + '&confirmer_sans_penalite=1').status_code == 200
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: None)
    assert app_test.get(PDF + '?retenue_choisie=1').headers['Location'] == f'{LETTRE}?retenue_choisie=1'

def test_depot_deja_rendu_la_lettre_se_reimprime_telle_quelle(app_test, db_test, moteur_pdf):  # noqa: F811
    _parti(app_test, db_test)
    _executer(db_test, "UPDATE restitutions_dg SET statut='Restitué', date_restitution='2026-05-15'")
    lettres = []
    for _ in range(2):
        _rend(app_test, '640,00')
        lettres.append(_t_espace(app_test.get(LETTRE)))
        assert app_test.get(PDF).status_code == 200 and app_test.get(f'/dg/{LOC}/pdf').status_code == 200
        assert 'À ne pas remettre' not in _t(app_test.get(APERCU))
        _creer_les_deux(app_test)
    assert lettres[0] == lettres[1]

def test_depot_garde_en_entier_rien_a_rendre_la_lettre_sort(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    _executer(db_test, "UPDATE restitutions_dg SET retenue_loyers=64000, deductions=64000, montant_restitue=0")
    _rend(app_test, '0,00')
    assert app_test.get(PDF).status_code == 200 and 'À ne pas remettre' not in _t(app_test.get(APERCU))
    assert 'gardés en trop' not in _t(app_test.get(BILAN))
    _executer(db_test, "UPDATE restitutions_dg SET retenue_loyers=63999, deductions=63999, montant_restitue=1")
    for adresse in (LETTRE, PDF):
        _refusee(app_test, adresse, moteur_pdf, 'mois_sans_loyer')

@pytest.mark.parametrize('ouverture, sort', [(-109500, True), (-109400, False), (0, False)])
def test_un_credit_d_ouverture_qui_couvre_le_du_laisse_sortir_la_lettre(app_test, db_test, moteur_pdf, ouverture, sort):  # noqa: F811
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    _creer_les_deux(app_test)
    _executer(db_test, "UPDATE locataires SET solde_ouverture=?", (ouverture,))
    assert _solde(DEPART)['bilan_flux']['total_du'] == 109500 + ouverture
    if sort:
        _rend(app_test, '640,00')
        assert app_test.get(PDF).status_code == 200
    else:
        _refusee(app_test, LETTRE, moteur_pdf, 'retenue_a_completer')

def test_une_dette_d_ouverture_non_retenue_est_dite(app_test, db_test, moteur_pdf):  # noqa: F811
    _parti(app_test, db_test)
    _creer_les_deux(app_test, 'aucun')
    _executer(db_test, "UPDATE locataires SET solde_ouverture=10000")
    page = _refusee(app_test, LETTRE, moteur_pdf, 'retenue_a_completer')
    assert 'restant dus : 100,00 €. La restitution enregistrée en retient 0,00 € : 100,00 € seraient rendus en trop' in _t(page)

def test_litige_une_retenue_contestee_sort_sur_la_lettre(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    _creer_les_deux(app_test, 'aucun')
    _executer(db_test, "UPDATE restitutions_dg SET statut='Litige', retenue_degradations=30000, deductions=30000, montant_restitue=34000")
    _rend(app_test, '340,00')
    _executer(db_test, "UPDATE locataires SET solde_ouverture=10000")
    _refusee(app_test, LETTRE, moteur_pdf, 'retenue_a_completer')
    for adresse in (LETTRE, PDF):
        assert app_test.get(adresse + '?retenue_choisie=1').status_code == 200

def test_la_majoration_n_est_pas_cachee_par_le_refus(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    for ancre in ('mois_sans_loyer', 'retenue_a_completer'):
        page = _t(_refusee(app_test, LETTRE, moteur_pdf, ancre))
        assert re.search(r'Pénalité de retard \(art\. 22 loi 89-462\) : [1-9][\d ]*,00 €', page)
        assert re.search(r'Pénalité : [1-9][\d ]*,00 €', _t(app_test.get('/dg')))
        _creer_les_deux(app_test)

def test_l_apercu_du_projet_dit_de_ne_pas_le_remettre(app_test, db_test):
    _parti(app_test, db_test)

    def dite():
        page = app_test.get(APERCU)
        assert page.status_code == 200
        bloc = re.search(r'<div data-testid="a-ne-pas-remettre"([^>]*)>(.*?)</div>', page.get_data(as_text=True), re.S)
        assert bloc is None or 'no-print' not in bloc.group(1)
        return bloc and html.unescape(bloc.group(2))
    assert 'loyer non créé avant la sortie (mai 2026, juin 2026)' in dite() and f'href="{BILAN}#mois_sans_loyer"' in dite()
    _creer_les_deux(app_test)
    assert "la retenue enregistrée n'est plus à jour" in dite() and f'href="{BILAN}#retenue_a_completer"' in dite()
    _executer(db_test, "UPDATE restitutions_dg SET retenue_loyers=64000, deductions=64000, montant_restitue=0")
    assert dite() is None

NE_PAS = "À ne pas remettre au locataire. La retenue enregistrée n'est plus à jour."
MAJORATION = r'Majoration de retard informative : [1-9][\d ]*,00 €'

def _solde_pdf(app_test, moteur, suite=''):
    """Documentation retirée de la version publique."""
    avant = len(moteur)
    assert app_test.get(f'{BILAN}/pdf{suite}').status_code == 200 and len(moteur) == avant + 1
    texte = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(moteur[-1]))).replace('\u202f', ' ')
    page = app_test.get(BILAN + suite).get_data(as_text=True)
    majoration = re.search(r'<div( class="no-print")?>\s*<div class="alert alert-danger py-2 mt-2 mb-0 small force-print">', page)
    return texte, 'data-testid="solde-a-ne-pas-remettre"' in page, bool(majoration and not majoration.group(1))

@pytest.mark.parametrize('statut', ['En cours', 'Litige'])
def test_solde_retenue_pas_a_jour_le_pdf_sort_avec_le_bandeau_et_sans_majoration(app_test, db_test, moteur_pdf, statut):  # noqa: F811
    _parti(app_test, db_test)
    _executer(db_test, "UPDATE restitutions_dg SET statut=?", (statut,))
    _creer_les_deux(app_test)
    texte, bandeau, imprimee = _solde_pdf(app_test, moteur_pdf)
    assert NE_PAS in texte and texte.index(NE_PAS) < texte.index('Parties') and 'Le locataire doit au bailleur 455,00 €' in texte
    assert 'Majoration de retard' not in texte and (bandeau, imprimee) == (True, False)
    assert 'Pénalité de retard (art. 22 loi 89-462)' in _t(app_test.get(BILAN))
    lien = re.search(r'<a href="([^"]+)"[^>]*>le PDF du solde</a>', app_test.get(BILAN).get_data(as_text=True)).group(1)
    assert lien == f'{BILAN}/pdf?retenue_choisie=1'
    texte, bandeau, imprimee = _solde_pdf(app_test, moteur_pdf, '?retenue_choisie=1')
    assert NE_PAS not in texte and re.search(MAJORATION, texte) and (bandeau, imprimee) == (False, True)

def test_solde_retenue_a_jour_ou_depot_rendu_rien_ne_change(app_test, db_test, moteur_pdf):  # noqa: F811
    _parti(app_test, db_test)
    _creer_les_deux(app_test, 'aucun')
    texte, bandeau, imprimee = _solde_pdf(app_test, moteur_pdf)
    assert NE_PAS not in texte and re.search(MAJORATION, texte) and (bandeau, imprimee) == (False, True)
    _executer(db_test, "UPDATE locataires SET solde_ouverture=10000")
    _executer(db_test, "UPDATE restitutions_dg SET statut='Restitué', date_restitution='2026-09-15'")
    texte, bandeau, imprimee = _solde_pdf(app_test, moteur_pdf)
    assert NE_PAS not in texte and re.search(MAJORATION, texte) and (bandeau, imprimee) == (False, True)
